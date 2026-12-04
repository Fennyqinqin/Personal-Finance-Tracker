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

app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "SEED_STARTER_DATA": True, "TESTING": True})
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

print("\nALL CHECKS PASSED. The backend works on this machine.")
