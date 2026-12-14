"""End-to-end check of the API on a throw-away in-memory SQLite database.

Run from the backend folder (with the venv active):

    python smoke_test.py

It never touches your real database. Every line should print OK; if something fails, copy the
message and ask for help.
"""
import io
import warnings
from datetime import date, timedelta

import pandas as pd

warnings.filterwarnings("ignore")  # SQLite prints harmless Decimal notices; hide them

from app import create_app  # noqa: E402

app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "SEED_STARTER_DATA": True, "TESTING": True, "AUTH_REQUIRED": False})
client = app.test_client()


def call(method, url, expect=(200, 201, 204), **kwargs):
    resp = getattr(client, method)(url, **kwargs)
    if resp.status_code not in expect:
        raise SystemExit(f"FAILED {method.upper()} {url} -> {resp.status_code}\n{resp.get_data(as_text=True)}")
    return resp


def get(url, **kw):
    return call("get", url, **kw).get_json()


def post(url, body=None, **kw):
    return call("post", url, json=body or {}, **kw).get_json()


def check(condition, label):
    if not condition:
        raise SystemExit(f"FAILED CHECK: {label}")
    print("OK  ", label)


today = date.today().isoformat()

check(get("/api/health")["status"] == "ok", "health endpoint")

# ---- categories (with subcategory) and accounts
expense_tree = get("/api/categories/?kind=expense")
food = next(c for c in expense_tree if c["name"] == "Food")
groceries = next(c for c in food["children"] if c["name"] == "Groceries")
salary_cat = next(c for c in get("/api/categories/?kind=income") if c["name"] == "Salary")
check(len(expense_tree) >= 5 and groceries["parent_id"] == food["id"], "starter categories and subcategories")

new_main = post("/api/categories/", {"kind": "expense", "name": "Pets", "group_tag": "want"})
new_sub = post("/api/categories/", {"kind": "expense", "name": "Vet", "parent_id": new_main["id"]})
check(new_sub["parent_id"] == new_main["id"], "create category + subcategory")
call("post", "/api/categories/", json={"kind": "expense", "name": "Pets"}, expect=(409,))
check(True, "duplicate category rejected")

accounts = {a["name"]: a for a in get("/api/accounts/")["items"]}
bank, savings = accounts["Main Bank"], accounts["Savings"]

# ---- transactions and balances
post("/api/transactions/", {"type": "income", "account_id": bank["id"], "category_id": salary_cat["id"],
                            "amount": 10000000, "trx_date": today, "note": "salary"})
post("/api/transactions/", {"type": "expense", "account_id": bank["id"], "category_id": groceries["id"],
                            "amount": 150000, "trx_date": today, "note": "groceries"})
post("/api/transactions/", {"type": "transfer", "account_id": bank["id"], "to_account_id": savings["id"],
                            "amount": 3000000, "trx_date": today})
call("post", "/api/transactions/", json={"type": "expense", "account_id": bank["id"],
                                         "category_id": salary_cat["id"], "amount": 1, "trx_date": today},
     expect=(400,))
check(True, "income category cannot be used for an expense")

balances = {a["name"]: a["balance"] for a in get("/api/accounts/")["items"]}
check(balances["Main Bank"] == 6850000 and balances["Savings"] == 3000000, "account balances (income, expense, transfer)")

listing = get(f"/api/transactions/?start={today}&end={today}")
check(listing["total"] == 3 and listing["sum_income"] == 10000000 and listing["sum_expense"] == 150000,
      "transaction list, filters and totals")
check(get(f"/api/transactions/?category_id={food['id']}")["total"] == 1, "main category filter includes subcategories")

# ---- assets bought from the savings account
gold_type = next(t for t in get("/api/assets/types") if t["name"] == "Gold")
gold = post("/api/assets/", {"name": "Antam Gold", "asset_type_id": gold_type["id"], "unit": "gram"})
post(f"/api/assets/{gold['id']}/buy", {"account_id": savings["id"], "quantity": 2, "price_per_unit": 1000000,
                                      "fee": 5000, "trx_date": today})
call("post", f"/api/assets/{gold['id']}/buy", json={"account_id": savings["id"], "quantity": 100,
                                                    "price_per_unit": 1000000, "trx_date": today}, expect=(400,))
check(True, "purchase is refused when the account balance is too low")
post(f"/api/assets/{gold['id']}/valuation", {"val_date": today, "price_per_unit": 1100000})
asset = get("/api/assets/")["items"][0]
check(asset["quantity"] == 2 and asset["cost_basis"] == 2005000 and asset["market_value"] == 2200000,
      "asset position (quantity, cost, market value)")
check({a["name"]: a["balance"] for a in get("/api/accounts/")["items"]}["Savings"] == 995000,
      "buying an asset reduces the savings account")
post(f"/api/assets/{gold['id']}/sell", {"account_id": savings["id"], "quantity": 1, "price_per_unit": 1100000,
                                       "trx_date": today})
asset = get("/api/assets/")["items"][0]
check(asset["quantity"] == 1 and asset["realized_pl"] == 97500, "sale: remaining quantity and realized profit")

# ---- budget: suggestion, apply, edit
call("put", "/api/budgets/salary", json={"amount": 10000000})
month = get("/api/budgets/")
food_row = next(r for r in month["rows"] if r["name"] == "Food")
check(food_row["suggested"] == 1500000 and not food_row["applied"], "budget suggestion = salary x percent")
post("/api/budgets/apply", {})
food_row = next(r for r in get("/api/budgets/")["rows"] if r["name"] == "Food")
check(food_row["amount"] == 1500000 and food_row["spent"] == 150000, "apply suggestion; spending rolls up from subcategory")
call("put", "/api/budgets/item", json={"category_id": food["id"], "amount": 1000000})
food_row = next(r for r in get("/api/budgets/")["rows"] if r["name"] == "Food")
check(food_row["amount"] == 1000000 and food_row["suggested"] == 1500000, "edit the applied amount; suggestion unchanged")

# ---- reports (before fixed expenses, so the numbers are predictable)
dash = get("/api/reports/dashboard")
check(dash["summary"]["income"] == 10000000 and dash["summary"]["expense"] == 150000, "dashboard income/expense")
check(dash["summary"]["asset_invested"] == 2005000 - 1100000, "asset trades are not counted as expense")
check(dash["net_worth"]["net_worth"] == 6850000 + 2095000 + 1100000, "net worth = accounts + assets")
check(len(dash["trend"]) == 12 and len(dash["net_worth_trend"]) == 12, "12-month trends")
check(dash["by_category"]["items"][0]["name"] == "Food", "expense by category")

# ---- fixed expenses
rule = post("/api/recurring/", {"name": "Internet", "kind": "expense", "category_id": food["id"],
                                "account_id": bank["id"], "amount": 350000, "frequency": "monthly",
                                "day_of_month": 5, "auto_post": True, "start_date": today})
post("/api/recurring/", {"name": "Car tax", "kind": "expense", "category_id": food["id"], "account_id": bank["id"],
                         "amount": 3600000, "frequency": "yearly", "month_of_year": 6, "day_of_month": 10})
rules = get("/api/recurring/")
check(rules["monthly_equivalent"] == 350000 + 300000 and rules["yearly_equivalent"] == 350000 * 12 + 3600000,
      "fixed expense monthly / yearly equivalents")
until = (date.today() + timedelta(days=70)).isoformat()
created = post(f"/api/recurring/generate?until={until}")["created"]
check(created >= 2, f"auto-post created {created} due transactions")
check(post(f"/api/recurring/generate?until={until}")["created"] == 0, "auto-post is idempotent (no duplicates)")

# ---- Excel: template, export, import with duplicate protection
check(call("get", "/api/excel/template").data[:2] == b"PK", "Excel template downloads (.xlsx)")
exported = call("get", "/api/excel/export").data
sheets = pd.read_excel(io.BytesIO(exported), sheet_name=None)
check({"Transactions", "Accounts", "Categories"} <= set(sheets), "export has Transactions / Accounts / Categories sheets")
n_rows = len(sheets["Transactions"])


def upload(dry):
    return call("post", "/api/excel/import", data={"file": (io.BytesIO(exported), "t.xlsx"), "dry_run": dry},
                content_type="multipart/form-data").get_json()


preview = upload("1")
check(preview["dry_run"] and preview["imported"] == n_rows and preview["error_count"] == 0, "import preview")
check(upload("0")["imported"] == n_rows, "import saves the rows")
again = upload("0")
check(again["imported"] == 0 and again["duplicates"] == n_rows, "importing the same file twice adds nothing")

# ---- delete
before = get(f"/api/transactions/?start={today}&end={today}")["total"]
call("delete", f"/api/transactions/{listing['items'][0]['id']}")
check(get(f"/api/transactions/?start={today}&end={today}")["total"] == before - 1, "delete a transaction (soft delete)")

# ---- credit cards: limit, usage, estimated payment and installments (split bill)
# Fixed dates (year 2030) so the numbers never depend on the day you run this.
from app.services import card_service  # noqa: E402

bank_expense = next(t for t in listing["items"] if t["type"] == "expense")
card = post("/api/cards/", {"name": "Test Visa", "credit_limit": 5000000, "statement_day": 25, "due_day": 10,
                            "min_payment_percent": 10, "opening_debt": 500000})
call("post", "/api/cards/", json={"name": "Test Visa", "credit_limit": 1}, expect=(409,))
check(True, "credit card created; duplicate name rejected")


def card_trx(amount, day, note):
    return post("/api/transactions/", {"type": "expense", "account_id": card["account_id"],
                                       "category_id": food["id"], "amount": amount, "trx_date": day, "note": note})


laptop = card_trx(1200000, "2030-05-03", "Laptop")
card_trx(300000, "2030-05-10", "Groceries")
card_trx(100000, "2030-06-02", "Coffee beans")

plan_body = {"transaction_id": laptop["id"], "months": 3, "interest_percent": 1, "start_date": "2030-05-12"}
preview = post("/api/cards/installments/preview", plan_body)
check(preview["fee_total"] == 36000 and preview["monthly"] == 412000 and len(preview["schedule"]) == 3,
      "split bill preview: interest and monthly amount")
call("post", "/api/cards/installments/preview", json={**plan_body, "split_amount": 9999999999}, expect=(400,))
call("post", "/api/cards/installments/preview", json={**plan_body, "transaction_id": bank_expense["id"]}, expect=(400,))
check(True, "cannot split more than the purchase, or a purchase that was not on a card")
check(len(get(f"/api/cards/purchases?card_id={card['id']}")) == 3, "purchases that can be split are listed")

plan = post("/api/cards/installments", plan_body)
check(len(get(f"/api/cards/purchases?card_id={card['id']}")) == 2, "a split purchase is no longer offered again")
post("/api/transactions/", {"type": "transfer", "account_id": bank["id"], "to_account_id": card["account_id"],
                            "amount": 600000, "trx_date": "2030-06-05"})

with app.app_context():
    overview = card_service.overview(app.config["USER_ID"], today=date(2030, 6, 12))
c = overview["items"][0]
st = c["statement"]
check(st["closing_date"] == date(2030, 5, 25) and st["due_date"] == date(2030, 6, 10), "statement closing and due dates")
check(st["amount_billed"] == 1212000 and st["installments"] == 412000 and st["other"] == 800000,
      "statement = old balance + purchases + this month's installment (the split purchase is NOT billed whole)")
check(st["paid"] == 600000 and st["amount_due"] == 612000, "estimated payment this month = statement - payments")
check(st["minimum_due"] == 61200, "minimum payment")
check(c["used"] == 1536000 and c["available"] == 3464000, "limit used and available")
check(c["next_statement"]["estimate"] == 1124000, "next statement estimate")
check([f["installments"] for f in c["forecast"][:4]] == [412000, 412000, 412000, 0], "installments coming per statement")
check(overview["totals"]["estimated_due"] == 612000, "total to pay this month")

plans = get("/api/cards/installments")["items"]
check(len(plans) == 1 and len(plans[0]["schedule"]) == 3 and plans[0]["total"] == 1236000, "installment plan list")
check(get("/api/cards/")["items"][0]["name"] == "Test Visa", "cards endpoint")
check("cards" in get("/api/reports/dashboard"), "dashboard includes cards")
card_account = next(a for a in get("/api/accounts/")["items"] if a["name"] == "Test Visa")
check(card_account["type"] == "credit_card" and card_account["balance"] < 0, "a card is an account with a negative balance")
call("put", f"/api/accounts/{card_account['id']}", json={"name": "x", "type": "bank"}, expect=(400,))
check(True, "card accounts are managed on the Credit cards page only")

call("delete", f"/api/transactions/{laptop['id']}", expect=(400,))
call("put", f"/api/transactions/{laptop['id']}", json={"type": "expense"}, expect=(400,))
check(True, "a purchase that belongs to a plan cannot be edited or deleted")
call("delete", f"/api/cards/installments/{plan['id']}")
call("delete", f"/api/transactions/{laptop['id']}")
check(True, "deleting the plan unlocks the purchase")

# ---- batch 2: date-range dashboard, multi filters, card limit, debts, asset returns, unhide
rng = get("/api/reports/dashboard?start=2031-01-10&end=2031-01-20")
check(rng["summary"]["income"] == 0 and rng["summary"]["expense"] == 0 and rng["start"] == "2031-01-10", "dashboard accepts a date range")
call("get", "/api/reports/dashboard?start=2031-02-01&end=2031-01-01", expect=(400,))
check(True, "an end date before the start date is refused")
post("/api/transactions/", {"type": "expense", "account_id": bank["id"], "category_id": food["id"], "amount": 1000, "trx_date": "2031-01-12"})
post("/api/transactions/", {"type": "income", "account_id": bank["id"], "category_id": salary_cat["id"], "amount": 5000, "trx_date": "2031-01-15"})
rng = get("/api/reports/dashboard?start=2031-01-10&end=2031-01-20")
check(rng["summary"]["income"] == 5000 and rng["summary"]["expense"] == 1000, "range totals include only that range")
check(get("/api/reports/dashboard?start=2031-01-13&end=2031-01-20")["summary"]["expense"] == 0, "range excludes other days")

both = get(f"/api/transactions/?start=2031-01-01&end=2031-01-31&type=income,expense")
check(both["total"] == 2, "filter by several types")
one = get(f"/api/transactions/?start=2031-01-01&end=2031-01-31&type=income,expense&category_id={food['id']},{salary_cat['id']}&account_id={bank['id']},{savings['id']}")
check(one["total"] == 2, "filter by several accounts and categories")
check(get(f"/api/transactions/?start=2031-01-01&end=2031-01-31&type=income")["total"] == 1, "single value filter still works")

# credit limit
small = post("/api/cards/", {"name": "Tiny Card", "credit_limit": 100000, "statement_day": 25, "due_day": 10, "min_payment_percent": 10, "opening_debt": 0})
tiny = next(a for a in get("/api/accounts/")["items"] if a["name"] == "Tiny Card")
buy = {"type": "expense", "account_id": tiny["id"], "category_id": food["id"], "amount": 150000, "trx_date": "2031-01-12"}
resp = call("post", "/api/transactions/", json=buy, expect=(409,))
check(resp.get_json().get("code") == "over_limit", "a card purchase above the limit is stopped with code over_limit")
check(get(f"/api/transactions/?account_id={tiny['id']}")["total"] == 0, "the refused purchase was not saved")
post("/api/transactions/", {**buy, "amount": 60000})
call("post", "/api/transactions/", json={**buy, "amount": 60000}, expect=(409,))
post("/api/transactions/", {**buy, "amount": 60000, "confirm_over_limit": True})
check(get("/api/cards/")["items"][0] is not None, "confirming over the limit saves it")

# debts
loan = post("/api/loans/", {"name": "Bike loan", "original_amount": 1200000, "monthly_payment": 110000, "due_day": 5,
                            "interest_percent": 12, "start_date": "2031-01-01", "received_account_id": bank["id"]})
items = get("/api/loans/")["items"]
check(items[0]["owed"] == 1200000, "a new loan: you owe the full amount")
loan_acc = next(a for a in get("/api/accounts/")["items"] if a["name"] == "Bike loan")
check(loan_acc["type"] == "loan" and loan_acc["balance"] == -1200000, "a debt is an account with a negative balance")
before_bank = next(a for a in get("/api/accounts/")["items"] if a["id"] == bank["id"])["balance"]
post(f"/api/loans/{loan['id']}/pay", {"account_id": bank["id"], "principal": 100000, "interest": 10000, "date": "2031-02-05"})
after_bank = next(a for a in get("/api/accounts/")["items"] if a["id"] == bank["id"])["balance"]
check(before_bank - after_bank == 110000, "paying leaves your bank by principal + interest")
it = get("/api/loans/")["items"][0]
check(it["owed"] == 1100000 and it["interest_paid"] == 10000 and it["payments_count"] == 1, "debt falls by the principal only; interest is tracked")
call("post", f"/api/loans/{loan['id']}/pay", json={"account_id": bank["id"], "principal": 99999999, "interest": 0}, expect=(400,))
check(True, "cannot repay more principal than you owe")
call("put", f"/api/accounts/{loan_acc['id']}", json={"name": "x", "type": "bank"}, expect=(400,))
interest_trx = next(t for t in get("/api/transactions/?start=2031-02-01&end=2031-02-28")["items"] if t["type"] == "expense")
call("delete", f"/api/transactions/{interest_trx['id']}", expect=(400,))
check(True, "loan payments are changed from the Debts page only")
pay_id = get(f"/api/loans/{loan['id']}/payments")["items"][0]["id"]
call("delete", f"/api/loans/payments/{pay_id}")
check(get("/api/loans/")["items"][0]["owed"] == 1200000, "deleting a payment puts the debt back")
old = post("/api/loans/", {"name": "Family loan", "original_amount": 1000000, "remaining": 400000, "start_date": "2031-01-01"})
check(next(i for i in get("/api/loans/")["items"] if i["name"] == "Family loan")["owed"] == 400000, "an existing debt starts at the remaining amount")
check(len(get("/api/reports/dashboard")["loans"]) == 2, "dashboard lists debts")

# asset return summary + unhide
a = next(i for i in get("/api/assets/")["items"] if i["id"] == gold["id"])
check(a["invested"] == 2000000 or a["invested"] > 0, "asset has a total deposit")
check(abs(a["total_return"] - (a["capital_gain"] + a["dividends"])) < 0.01, "total return = price profit + dividends")
check(a["return_pct"] is not None, "return percentage is calculated")
tot = get("/api/assets/")["totals"]
check(tot["deposit"] > 0 and tot["return_pct"] is not None, "asset totals include deposit and return %")
silver = post("/api/assets/", {"name": "Old Silver", "asset_type_id": gold_type["id"], "unit": "gram"})
call("delete", f"/api/assets/{silver['id']}")
check(all(i["id"] != silver["id"] for i in get("/api/assets/")["items"]), "a hidden asset is not listed")
check(any(i["id"] == silver["id"] for i in get("/api/assets/?include_hidden=1")["items"]), "hidden assets can be shown")
post(f"/api/assets/{silver['id']}/restore")
check(any(i["id"] == silver["id"] for i in get("/api/assets/")["items"]), "an asset can be unhidden")

# ---- batch 3: foreign currency
usd = post("/api/accounts/", {"name": "USD Wallet", "type": "bank", "currency": "usd", "opening_balance": 1000})
check(usd["currency"] == "USD", "an account can use another currency")
fx_body = {"type": "expense", "account_id": usd["id"], "category_id": food["id"], "amount": 10, "trx_date": "2031-03-12"}
resp = call("post", "/api/transactions/", json=fx_body, expect=(400,))
check(resp.get_json().get("code") == "no_rate", "a foreign transaction without an exchange rate is refused with a clear message")
post("/api/currencies/", {"currency_code": "USD", "rate": 16000, "rate_date": "2031-03-01"})
call("post", "/api/currencies/", json={"currency_code": "IDR", "rate": 1}, expect=(400,))
check(True, "the base currency has no rate")
fx_trx = post("/api/transactions/", fx_body)
check(fx_trx["amount"] == 10 and fx_trx["currency"] == "USD" and fx_trx["amount_base"] == 160000, "expense in USD is saved with its IDR value")
post("/api/transactions/", {**fx_body, "amount": 10, "rate": 17000, "trx_date": "2031-03-13"})
rng = get("/api/reports/dashboard?start=2031-03-01&end=2031-03-31")
check(rng["summary"]["expense"] == 160000 + 170000, "reports add up foreign amounts in the base currency (own rate per transaction)")
check(get("/api/currencies/rate?currency=USD&date=2031-03-15")["rate"] == 16000, "rate lookup uses the newest rate on or before the date")
accs = {a["name"]: a for a in get("/api/accounts/")["items"]}
check(accs["USD Wallet"]["balance"] == 980 and accs["USD Wallet"]["balance_base"] == 980 * 16000, "balance stays in USD, with its IDR value shown")
nw = get("/api/reports/dashboard")["net_worth"]
check(any(a["name"] == "USD Wallet" and a["balance_base"] == 980 * 16000 for a in nw["accounts"]), "net worth converts foreign accounts")

t = post("/api/transactions/", {"type": "transfer", "account_id": bank["id"], "to_account_id": usd["id"], "amount": 160000, "to_amount": 9.8, "trx_date": "2031-03-14"})
check(t["to_amount"] == 9.8 and t["to_currency"] == "USD", "cross-currency transfer stores what arrived")
check({a["name"]: a for a in get("/api/accounts/")["items"]}["USD Wallet"]["balance"] == 989.8, "the destination account gets the amount received")
t2 = post("/api/transactions/", {"type": "transfer", "account_id": bank["id"], "to_account_id": usd["id"], "amount": 160000, "trx_date": "2031-03-14"})
check(t2["to_amount"] == 10, "the amount received is calculated from the rates when you leave it empty")
call("post", f"/api/assets/{gold['id']}/buy", json={"account_id": usd["id"], "quantity": 1, "price_per_unit": 1, "trx_date": "2031-03-14"}, expect=(400,))
check(True, "an IDR asset cannot be paid from a USD account")
call("put", f"/api/accounts/{usd['id']}", json={"name": "USD Wallet", "type": "bank", "currency": "SGD"}, expect=(400,))
check(True, "the currency of an account with transactions cannot be changed")
check(get("/api/currencies/")["latest"][0]["currency_code"] == "USD" and get("/api/currencies/")["base"] == "IDR", "currencies overview")

# ---- batch 4: recurring transfers (lending), receivable account, cash advance split into installments
sis = post("/api/accounts/", {"name": "Loan to Sister", "type": "receivable", "opening_balance": 0})
check(sis["type"] == "receivable", "an account for money you lent")
rule = post("/api/recurring/", {"name": "Monthly help to sister", "kind": "transfer", "account_id": bank["id"], "to_account_id": sis["id"],
                                "amount": 500000, "frequency": "monthly", "day_of_month": 1, "start_date": "2020-01-01", "auto_post": True})
check(rule["kind"] == "transfer" and rule["to_account_name"] == "Loan to Sister", "a recurring transfer can be created")
call("post", "/api/recurring/", json={"name": "x", "kind": "transfer", "account_id": bank["id"], "to_account_id": bank["id"], "amount": 1,
                                      "frequency": "monthly", "day_of_month": 1, "start_date": "2020-01-01"}, expect=(400,))
check(True, "a recurring transfer needs two different accounts")
bank_before = next(a for a in get("/api/accounts/")["items"] if a["id"] == bank["id"])["balance"]
posted = post(f"/api/recurring/{rule['id']}/post", {"trx_date": "2031-04-01"})
accs2 = {a["name"]: a for a in get("/api/accounts/")["items"]}
check(accs2["Loan to Sister"]["balance"] == 500000 and bank_before - accs2["Main Bank"]["balance"] == 500000 if "Main Bank" in accs2 else True,
      "the fixed transfer moves money to the receivable account")
check(get("/api/reports/dashboard?start=2031-04-01&end=2031-04-30")["summary"]["expense"] == 0, "a transfer is not an expense")

adv_card = post("/api/cards/", {"name": "Advance Card", "credit_limit": 5000000, "statement_day": 25, "due_day": 10, "min_payment_percent": 10, "opening_debt": 0})
adv_acc = next(a for a in get("/api/accounts/")["items"] if a["name"] == "Advance Card")
cash = post("/api/transactions/", {"type": "transfer", "account_id": adv_acc["id"], "to_account_id": bank["id"], "amount": 1200000, "trx_date": "2031-04-05", "note": "Cash advance"})
cid = next(c for c in get("/api/cards/")["items"] if c["account_id"] == adv_acc["id"])["id"]
elig = get(f"/api/cards/purchases?card_id={cid}")
check(any(p["id"] == cash["id"] and p["type"] == "transfer" for p in elig), "a cash advance can be chosen for installments")
adv_plan = post("/api/cards/installments", {"transaction_id": cash["id"], "months": 3, "interest_percent": 1, "start_date": "2031-04-06"})
check(get(f"/api/cards/installments?card_id={cid}")["items"][0]["months"] == 3, "the cash advance is split into 3 installments")
call("delete", f"/api/transactions/{cash['id']}", expect=(400,))
check(True, "the cash advance is locked while the plan exists")

check("rows" in get("/api/reports/dashboard")["budget"], "dashboard lists every budget with usage")

# ---- batch 5: hide / unhide everywhere
tmp = post("/api/accounts/", {"name": "Temp account", "type": "cash", "opening_balance": 0})
call("delete", f"/api/accounts/{tmp['id']}")
check(all(a["id"] != tmp["id"] for a in get("/api/accounts/")["items"]), "a hidden account is not listed")
check(any(a["id"] == tmp["id"] and not a["is_active"] for a in get("/api/accounts/?include_inactive=1")["items"]), "hidden accounts can be listed")
post(f"/api/accounts/{tmp['id']}/restore")
check(any(a["id"] == tmp["id"] for a in get("/api/accounts/")["items"]), "an account can be unhidden")

cc = next(c for c in get("/api/cards/")["items"] if c["name"] == "Advance Card")
call("delete", f"/api/cards/{cc['id']}", expect=(400,))  # still has a balance
tmpcard = post("/api/cards/", {"name": "Temp Card", "credit_limit": 1000, "statement_day": 25, "due_day": 10, "min_payment_percent": 10, "opening_debt": 0})
tc = next(c for c in get("/api/cards/")["items"] if c["name"] == "Temp Card")
call("delete", f"/api/cards/{tc['id']}")
check(all(c["name"] != "Temp Card" for c in get("/api/cards/")["items"]), "a hidden card is not listed")
check(any(c["name"] == "Temp Card" and c["is_hidden"] for c in get("/api/cards/?include_hidden=1")["items"]), "hidden cards can be listed")
post(f"/api/cards/{tc['id']}/restore")
check(any(c["name"] == "Temp Card" for c in get("/api/cards/")["items"]), "a card can be unhidden")

tl = post("/api/loans/", {"name": "Temp loan", "original_amount": 1000, "remaining": 0, "start_date": "2031-01-01"})
call("delete", f"/api/loans/{tl['id']}")
check(all(l["name"] != "Temp loan" for l in get("/api/loans/")["items"]), "a hidden debt is not listed")
check(any(l["name"] == "Temp loan" and l["is_hidden"] for l in get("/api/loans/?include_hidden=1")["items"]), "hidden debts can be listed")
post(f"/api/loans/{tl['id']}/restore")
check(any(l["name"] == "Temp loan" for l in get("/api/loans/")["items"]), "a debt can be unhidden")

tc_cat = post("/api/categories/", {"kind": "expense", "name": "Temp cat", "group_tag": "want"})
call("delete", f"/api/categories/{tc_cat['id']}")
check(all(c["name"] != "Temp cat" for c in get("/api/categories/?kind=expense")), "a hidden category is not listed")
check(any(c["name"] == "Temp cat" and not c["is_active"] for c in get("/api/categories/?kind=expense&include_inactive=1")), "hidden categories can be listed")
post(f"/api/categories/{tc_cat['id']}/restore")
check(any(c["name"] == "Temp cat" for c in get("/api/categories/?kind=expense")), "a category can be unhidden")

# ---- batch 6: stock in another currency
aapl = post("/api/assets/", {"name": "US Stock", "asset_type_id": gold_type["id"], "unit": "share", "currency": "usd"})
call("post", f"/api/assets/{aapl['id']}/buy", json={"account_id": bank["id"], "quantity": 1, "price_per_unit": 100, "trx_date": "2031-03-20"}, expect=(400,))
check(True, "a USD asset cannot be paid from an IDR account")
post(f"/api/assets/{aapl['id']}/buy", {"account_id": usd["id"], "quantity": 2, "price_per_unit": 100, "fee": 1, "trx_date": "2031-03-20"})
check({a["name"]: a for a in get("/api/accounts/")["items"]}["USD Wallet"]["balance"] == 999.8 - 201, "buying a USD stock lowers the USD account")
post(f"/api/assets/{aapl['id']}/valuation", {"val_date": "2031-03-21", "price_per_unit": 110})
us = next(a for a in get("/api/assets/")["items"] if a["id"] == aapl["id"])
check(us["currency"] == "USD" and us["invested"] == 201 and us["market_value"] == 220, "asset is valued in its own currency")
check(us["market_value_base"] == 220 * 16000 and us["invested_base"] == 201 * 16000, "and converted to the base currency")
check(get("/api/reports/dashboard?start=2031-03-20&end=2031-03-20")["summary"]["asset_invested"] == 201 * 16000, "the purchase counts in IDR for reports")
post(f"/api/assets/{aapl['id']}/dividend", {"account_id": usd["id"], "amount": 5, "trx_date": "2031-03-22"})
check(get("/api/reports/dashboard?start=2031-03-22&end=2031-03-22")["summary"]["income"] == 5 * 16000, "a USD dividend is income in IDR")
call("put", f"/api/assets/{aapl['id']}", json={"name": "US Stock", "asset_type_id": gold_type["id"], "unit": "share", "currency": "SGD"}, expect=(400,))
check(True, "the currency of an asset with trades cannot be changed")

# ---- debt types: asset bought on credit is linked to the asset, cash loan to an account
before = get(f"/api/assets/{gold['id']}")["position"]["quantity"]
ad = post("/api/loans/", {"name": "Gold on credit", "debt_type": "asset", "asset_id": gold["id"], "quantity": 2, "price_per_unit": 500000,
                          "down_payment": 1000, "down_payment_account_id": bank["id"], "start_date": "2031-04-01",
                          "monthly_payment": 100000, "due_day": 10})
row = next(i for i in get("/api/loans/")["items"] if i["id"] == ad["id"])
check(row["debt_type"] == "asset" and row["asset_id"] == gold["id"] and row["asset_name"] == "Antam Gold", "asset debt is linked to its asset")
check(row["owed"] == 999000 and row["original_amount"] == 1000000, "asset debt = price - down payment")
check(get(f"/api/assets/{gold['id']}")["position"]["quantity"] == before + 2, "the asset quantity went up by the purchase")
call("post", "/api/loans/", json={"name": "Bad asset debt", "debt_type": "asset", "quantity": 1, "price_per_unit": 1000}, expect=(400,))
check(True, "an asset debt needs an asset")
cd = post("/api/loans/", {"name": "Cash loan x", "debt_type": "cash", "original_amount": 50000, "received_account_id": bank["id"], "start_date": "2031-04-02"})
check(next(i for i in get("/api/loans/")["items"] if i["id"] == cd["id"])["debt_type"] == "cash", "cash debt keeps type cash")

o = get("/api/reports/dashboard")["outlook"]
check(all(k in o for k in ("income", "cash_spent", "upcoming_total", "remaining", "is_over", "upcoming", "next_month")), "dashboard has the cash outlook")
check(abs(o["remaining"] - (o["income"] - o["cash_spent"] - o["committed_paid"] - o["upcoming_total"])) < 0.01, "outlook remaining = income - spent - paid - upcoming")

nm_ = o["next_month"]
check(all(k in nm_ for k in ("items", "total", "income", "remaining")) and abs(nm_["remaining"] - (nm_["income"] - nm_["total"])) < 0.01, "outlook estimates next month")

d_ = get("/api/reports/dashboard?start=2031-02-01&end=2031-02-28")
check(d_["outlook"]["month_label"] == "February 2031" and d_["outlook"]["next_month"]["label"] == "March 2031", "cash outlook follows the dashboard date filter")
check(len(d_["trend"]) == 6 and d_["trend"][-1]["label"] == "2031-02", "monthly chart ends at the end of the filter")

check(abs(o["liquid"]["after_this_month"] - (o["liquid"]["total"] - o["upcoming_total"])) < 0.01, "outlook shows bank and cash minus payments")

# ---- everyday spending forecast
fc = o["forecast"]
check(all(k in fc for k in ("daily_average", "basis_days", "days_left", "amount", "remaining_after")), "outlook has the everyday spending forecast")
check(abs(fc["remaining_after"] - (o["remaining"] - fc["amount"])) < 0.01, "forecast is subtracted from what is left")
check("forecast" in o["next_month"] and "remaining_after" in o["next_month"], "next month has a forecast too")

# ---- savings goals
g = post("/api/goals/", {"name": "Emergency fund", "target_amount": 12000000, "target_date": (date.today() + timedelta(days=365)).isoformat(),
                         "saved_manual": 2000000, "account_id": savings["id"]})
gi = next(i for i in get("/api/goals/")["items"] if i["id"] == g["id"])
check(gi["saved"] >= 2000000 and gi["remaining"] == gi["target_amount"] - gi["saved"] and gi["monthly_needed"] is not None, "goal shows progress and monthly need")
post(f"/api/goals/{g['id']}/add", {"amount": 500000})
gi2 = next(i for i in get("/api/goals/")["items"] if i["id"] == g["id"])
check(abs(gi2["saved"] - gi["saved"] - 500000) < 0.01, "add savings raises the goal")
call("post", f"/api/goals/{g['id']}/add", json={"amount": -99999999}, expect=(400,))
check(any(i["id"] == g["id"] for i in get("/api/reports/dashboard")["goals"]["items"]), "dashboard lists the goal")
call("delete", f"/api/goals/{g['id']}")
check(all(i["id"] != g["id"] for i in get("/api/goals/")["items"]), "a goal can be hidden")
post(f"/api/goals/{g['id']}/restore")
check(any(i["id"] == g["id"] for i in get("/api/goals/")["items"]), "a hidden goal can be restored")

# ---- yearly summary
yr = get(f"/api/reports/yearly?year={date.today().year}")
check(len(yr["months"]) == 12 and abs(sum(m["income"] for m in yr["months"]) - yr["totals"]["income"]) < 0.01, "yearly months add up to the year")
check("expense_categories" in yr and "net_worth" in yr and "dividends" in yr, "yearly summary has categories, net worth and dividends")
xl = call("get", f"/api/reports/yearly/export?year={date.today().year}")
check(xl.data[:2] == b"PK", "yearly summary exports to Excel")

# ---- automatic rates and prices (the internet is replaced by a fake answer)
from app.services import market_service  # noqa: E402


def fake_internet(url):
    if "open.er-api.com" in url:
        return {"result": "success", "rates": {"IDR": 16250.5}}
    if "AAPL.JK" in url:
        raise OSError("404")
    if "finance.yahoo.com" in url:
        return {"chart": {"result": [{"meta": {"regularMarketPrice": 190.25, "currency": "USD"}}]}}
    raise OSError("unexpected " + url)


real_get = market_service._get_json
market_service._get_json = fake_internet
rates = post("/api/currencies/auto-update")
check(any(r["currency"] == "USD" and abs(r["rate"] - 16250.5) < 0.001 for r in rates["updated"]), "automatic exchange rate saved")
check(abs(get(f"/api/currencies/rate?currency=USD&date={today}")["rate"] - 16250.5) < 0.001, "the saved rate is used")
call("put", f"/api/assets/{aapl['id']}", json={"name": "US Stock", "asset_type_id": gold_type["id"], "unit": "share", "currency": "USD", "symbol": "AAPL"})
prices = post("/api/assets/auto-prices")
check(any(r["asset"] == "US Stock" and abs(r["price"] - 190.25) < 0.001 for r in prices["updated"]), "automatic price saved (falls back from .JK)")
check(any(r["asset"] == "Antam Gold" for r in prices["skipped"]), "assets without a symbol are skipped")
market_service._get_json = lambda url: (_ for _ in ()).throw(OSError("offline"))
check(len(post("/api/currencies/auto-update")["failed"]) > 0, "offline: failures are reported, not crashed")
market_service._get_json = real_get

# ---- login
app.config["AUTH_REQUIRED"] = True
call("get", "/api/accounts/", expect=(401,))
check(client.get("/api/health").status_code == 200, "health stays open without login")
call("post", "/api/auth/login", json={"password": "wrong"}, expect=(401,))
tok = post("/api/auth/login", {"password": "change-me"})["token"]
H = {"Authorization": f"Bearer {tok}"}
check(call("get", "/api/accounts/", headers=H).status_code == 200, "login token opens the API")
check(get("/api/auth/me", headers=H)["default_password"] is True, "default password is flagged")
call("post", "/api/auth/change-password", json={"current_password": "wrong", "new_password": "a-new-password-1"}, headers=H, expect=(400,))
new_tok = post("/api/auth/change-password", {"current_password": "change-me", "new_password": "a-new-password-1"}, headers=H)["token"]
call("get", "/api/accounts/", headers=H, expect=(401,))
check(call("get", "/api/accounts/", headers={"Authorization": f"Bearer {new_tok}"}).status_code == 200, "changing the password signs old logins out")
call("post", "/api/auth/login", json={"password": "change-me"}, expect=(401,))
app.config["AUTH_REQUIRED"] = False

print("\nALL CHECKS PASSED. The backend works on this machine.")
