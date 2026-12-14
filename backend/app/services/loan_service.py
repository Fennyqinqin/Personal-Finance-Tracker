"""Debts / loans.

A loan is an account of type 'loan' whose balance is NEGATIVE while you owe money (like a credit card),
so net worth subtracts your debt automatically.

  - borrowing money  = transfer FROM the loan account TO your bank account (debt goes up, bank goes up)
  - paying back      = transfer FROM your bank TO the loan account (principal, lowers the debt)
                       + an expense "Loan Interest" for the interest part (a real cost)
"""
from datetime import date
from decimal import ROUND_HALF_UP

from ..models import Account, Asset, AssetTransaction, Category, Loan, LoanPayment, Transaction, db
from ..utils import CENT, ZERO, ApiError, D, add_months, money, occurrence_date, parse_date, quantity
from . import fx_service
from .balance_service import account_balances

INTEREST_CATEGORY = "Loan Interest"


def owed_now(user_id, account_id, today=None):
    return max(ZERO, -D(account_balances(user_id, today or date.today()).get(account_id, ZERO)))


def _interest_category(user_id):
    cat = Category.query.filter_by(user_id=user_id, kind="expense", parent_id=None, name=INTEREST_CATEGORY).first()
    if cat is None:
        cat = Category(user_id=user_id, kind="expense", name=INTEREST_CATEGORY, group_tag="need", color="#b45309")
        db.session.add(cat)
        db.session.flush()
    elif not cat.is_active:
        cat.is_active = True
    return cat


def locked_transaction_ids(user_id):
    """Transactions created by loan payments: they are changed from the Debts page only."""
    ids = set()
    for a, b in db.session.query(LoanPayment.principal_trx_id, LoanPayment.interest_trx_id).filter(
        LoanPayment.user_id == user_id
    ):
        ids.update(x for x in (a, b) if x)
    return ids


def next_due(due_day, paid_this_month, today):
    """Next installment date: this month's due day, or next month's once this month is paid."""
    this = occurrence_date(today.year, today.month, due_day)
    if this >= today and not paid_this_month:
        return this
    if this < today or paid_this_month:
        y, m = add_months(today.year, today.month, 1)
        return occurrence_date(y, m, due_day)
    return this


def _live_payments(user_id, loan_ids):
    """Payments whose principal/interest transactions still exist."""
    rows = LoanPayment.query.filter(LoanPayment.user_id == user_id, LoanPayment.loan_id.in_(loan_ids)).all() if loan_ids else []
    ids = locked = {x for r in rows for x in (r.principal_trx_id, r.interest_trx_id) if x}
    dead = set()
    if ids:
        dead = {t.id for t in Transaction.query.filter(Transaction.id.in_(ids), Transaction.is_deleted == True).all()}  # noqa: E712
    return [r for r in rows if not ({r.principal_trx_id, r.interest_trx_id} & dead)]


def overview(user_id, today=None, include_hidden=False):
    today = today or date.today()
    pairs = (
        db.session.query(Loan, Account).join(Account, Account.id == Loan.account_id)
        .filter(Loan.user_id == user_id, (Account.is_active == True) | (include_hidden == True))  # noqa: E712
        .order_by(Account.name).all()
    )
    balances = account_balances(user_id, today)
    assets = {a.id: a.name for a in Asset.query.filter_by(user_id=user_id).all()}
    payments = _live_payments(user_id, [l.id for l, _ in pairs])
    by_loan = {}
    for p in payments:
        by_loan.setdefault(p.loan_id, []).append(p)

    items = []
    for loan, acc in pairs:
        owed = max(ZERO, -D(balances.get(acc.id, ZERO)))
        original = D(loan.original_amount)
        mine = by_loan.get(loan.id, [])
        paid_this_month = any(p.pay_date.year == today.year and p.pay_date.month == today.month for p in mine)
        monthly = D(loan.monthly_payment)
        items.append({
            "id": loan.id, "account_id": acc.id, "name": acc.name, "lender": loan.lender, "is_hidden": not acc.is_active,
            "original_amount": original, "owed": owed,
            "repaid": max(ZERO, original - owed),
            "progress_percent": (max(ZERO, original - owed) / original * 100) if original > 0 else ZERO,
            "interest_percent": D(loan.interest_percent), "monthly_payment": monthly,
            "due_day": int(loan.due_day), "term_months": loan.term_months, "start_date": loan.start_date,
            "note": loan.note,
            "debt_type": loan.debt_type or "cash",
            "asset_id": loan.asset_id, "asset_name": assets.get(loan.asset_id),
            "next_due_date": next_due(int(loan.due_day), paid_this_month, today) if owed > 0 else None,
            "paid_this_month": paid_this_month,
            "payments_count": len(mine),
            "interest_paid": sum((D(p.interest) for p in mine), ZERO),
            "principal_paid": sum((D(p.principal) for p in mine), ZERO),
            "months_left": int(-(-owed // monthly)) if monthly > 0 and owed > 0 else None,
            "is_closed": owed <= 0,
        })
    shown = [i for i in items if not i["is_hidden"]]
    totals = {
        "owed": sum((i["owed"] for i in shown), ZERO),
        "monthly": sum((i["monthly_payment"] for i in shown if not i["is_closed"]), ZERO),
        "interest_paid": sum((i["interest_paid"] for i in shown), ZERO),
    }
    return {"items": items, "totals": totals}


def payment_history(user_id, loan_id):
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    rows = _live_payments(user_id, [loan.id])
    rows.sort(key=lambda r: (r.pay_date, r.id), reverse=True)
    return [{"id": r.id, "pay_date": r.pay_date, "principal": r.principal, "interest": r.interest,
             "total": D(r.principal) + D(r.interest)} for r in rows]


def _check_account(user_id, account_id, label):
    acc = Account.query.filter_by(id=account_id, user_id=user_id).first() if account_id not in (None, "") else None
    if acc is None:
        raise ApiError(f"{label} not found", 404)
    if acc.type in ("loan", "credit_card"):
        raise ApiError(f"{label} must be a cash, bank, savings or e-wallet account")
    fx_service.require_base_account(user_id, acc, label)
    return acc


def _check_asset(user_id, asset_id):
    asset = Asset.query.filter_by(id=asset_id, user_id=user_id).first() if asset_id not in (None, "") else None
    if asset is None:
        raise ApiError("Choose the asset that was bought with this debt")
    if (asset.currency_code or "").upper() != fx_service.base_currency(user_id):
        raise ApiError("A debt is in your base currency, so the asset must be in the base currency too")
    return asset


def create_loan(user_id, data):
    """data: name, lender, original_amount, remaining (default = original), monthly_payment, due_day,
    interest_percent, term_months, start_date, note, received_account_id (optional),
    debt_type: 'cash' (money paid into an account) or 'asset' (an asset was bought on credit),
    asset debts: asset_id, and when the purchase is new also quantity, price_per_unit,
    down_payment + down_payment_account_id (optional)."""
    debt_type = (data.get("debt_type") or "cash").strip().lower()
    if debt_type not in ("cash", "asset"):
        raise ApiError("Debt type must be cash or asset")
    if debt_type == "asset":
        return _create_asset_debt(user_id, data)
    name = (data.get("name") or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    if any(a.name.strip().lower() == name.lower() for a in Account.query.filter_by(user_id=user_id).all()):
        raise ApiError(f"An account named '{name}' already exists", 409)
    original = money(data.get("original_amount"), "amount borrowed")
    remaining = original if data.get("remaining") in (None, "") else money(data.get("remaining"), "remaining debt", allow_zero=True)
    if remaining > original:
        raise ApiError("The remaining debt cannot be more than the amount borrowed")
    try:
        due_day = int(data.get("due_day") or 1)
    except (TypeError, ValueError):
        raise ApiError("Due day must be a number between 1 and 31")
    if not 1 <= due_day <= 31:
        raise ApiError("Due day must be between 1 and 31")
    monthly = money(data.get("monthly_payment") or 0, "monthly payment", allow_zero=True)
    interest = D(data.get("interest_percent") or 0)
    if not 0 <= interest <= 1000:
        raise ApiError("Interest must be between 0 and 1000 percent per year")
    term = data.get("term_months")
    term = int(term) if term not in (None, "") else None
    if term is not None and not 1 <= term <= 600:
        raise ApiError("Term must be between 1 and 600 months")
    start = parse_date(data.get("start_date") or date.today(), "start date")

    received_id = data.get("received_account_id")
    received = _check_account(user_id, received_id, "Receiving account") if received_id not in (None, "") else None
    if received is not None and remaining != original:
        raise ApiError("Money you received now must equal the amount borrowed (leave remaining empty)")

    acc = Account(user_id=user_id, name=name, type="loan", opening_balance=ZERO if received else -remaining,
                  currency_code=fx_service.base_currency(user_id))
    db.session.add(acc)
    db.session.flush()
    loan = Loan(
        user_id=user_id, account_id=acc.id, lender=(data.get("lender") or "").strip()[:100] or None,
        original_amount=original, interest_percent=interest, monthly_payment=monthly, due_day=due_day,
        start_date=start, term_months=term, note=(data.get("note") or "").strip()[:255] or None,
        debt_type="cash",
    )
    db.session.add(loan)
    if received is not None:  # the cash arrives in your account; the debt appears on the loan account
        db.session.add(Transaction(
            user_id=user_id, account_id=acc.id, to_account_id=received.id, type="transfer",
            amount=original, trx_date=start, note=f"Loan received: {name}"[:255],
        ))
    db.session.commit()
    return loan


def _create_asset_debt(user_id, data):
    """A debt for something you bought on credit (motorbike, gold, property...), linked to that asset.
    New purchase: the asset is bought FROM the debt account (so the debt appears) and an optional
    down payment is paid from one of your accounts. Existing debt: only the link is saved."""
    name = (data.get("name") or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    if any(a.name.strip().lower() == name.lower() for a in Account.query.filter_by(user_id=user_id).all()):
        raise ApiError(f"An account named '{name}' already exists", 409)
    asset = _check_asset(user_id, data.get("asset_id"))
    try:
        due_day = int(data.get("due_day") or 1)
    except (TypeError, ValueError):
        raise ApiError("Due day must be a number between 1 and 31")
    if not 1 <= due_day <= 31:
        raise ApiError("Due day must be between 1 and 31")
    monthly = money(data.get("monthly_payment") or 0, "monthly payment", allow_zero=True)
    interest = D(data.get("interest_percent") or 0)
    if not 0 <= interest <= 1000:
        raise ApiError("Interest must be between 0 and 1000 percent per year")
    term = data.get("term_months")
    term = int(term) if term not in (None, "") else None
    if term is not None and not 1 <= term <= 600:
        raise ApiError("Term must be between 1 and 600 months")
    start = parse_date(data.get("start_date") or date.today(), "start date")
    record = bool(data.get("record_purchase", True))

    if record:
        qty = quantity(data.get("quantity"))
        price = money(data.get("price_per_unit"), "price per unit")
        total = (qty * price).quantize(CENT, rounding=ROUND_HALF_UP)
        down = money(data.get("down_payment") or 0, "down payment", allow_zero=True)
        if down > total:
            raise ApiError("The down payment cannot be more than the price of the asset")
        down_acc = None
        if down > 0:
            down_acc = _check_account(user_id, data.get("down_payment_account_id"), "Down payment account")
            if D(account_balances(user_id, start).get(down_acc.id, ZERO)) < down:
                raise ApiError(f"Not enough balance in '{down_acc.name}' for the down payment")
        original, opening = total, ZERO
    else:
        original = money(data.get("original_amount"), "amount borrowed")
        remaining = original if data.get("remaining") in (None, "") else money(data.get("remaining"), "remaining debt", allow_zero=True)
        if remaining > original:
            raise ApiError("The remaining debt cannot be more than the amount borrowed")
        opening = -remaining

    acc = Account(user_id=user_id, name=name, type="loan", opening_balance=opening,
                  currency_code=fx_service.base_currency(user_id))
    db.session.add(acc)
    db.session.flush()
    loan = Loan(
        user_id=user_id, account_id=acc.id, lender=(data.get("lender") or "").strip()[:100] or None,
        original_amount=original, interest_percent=interest, monthly_payment=monthly, due_day=due_day,
        start_date=start, term_months=term, note=(data.get("note") or "").strip()[:255] or None,
        debt_type="asset", asset_id=asset.id,
    )
    db.session.add(loan)
    if record:
        atx = AssetTransaction(asset_id=asset.id, type="buy", quantity=qty, price_per_unit=price, fee=ZERO,
                               trx_date=start, account_id=acc.id, note=f"Bought on credit: {name}"[:255])
        db.session.add(atx)
        db.session.flush()
        db.session.add(Transaction(
            user_id=user_id, account_id=acc.id, type="asset_buy", amount=total, trx_date=start, asset_trx_id=atx.id,
            note=f"Buy {asset.name} {qty.normalize():f} {asset.unit} @ {price:,.2f} (on credit)"[:255],
        ))
        if down > 0:
            db.session.add(Transaction(
                user_id=user_id, account_id=down_acc.id, to_account_id=acc.id, type="transfer", amount=down,
                trx_date=start, note=f"Down payment: {name}"[:255],
            ))
    db.session.commit()
    return loan


def borrow_more(user_id, loan_id, data):
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    acct = _check_account(user_id, data.get("account_id"), "Receiving account")
    amount = money(data.get("amount"), "amount")
    trx = Transaction(
        user_id=user_id, account_id=loan.account_id, to_account_id=acct.id, type="transfer", amount=amount,
        trx_date=parse_date(data.get("date") or date.today(), "date"),
        note=((data.get("note") or "").strip() or "Borrowed more")[:255],
    )
    db.session.add(trx)
    loan.original_amount = D(loan.original_amount) + amount
    db.session.commit()
    return trx


def pay(user_id, loan_id, data):
    """Repay: principal (transfer to the loan account) + interest (expense)."""
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    acct = _check_account(user_id, data.get("account_id"), "Paying account")
    principal = money(data.get("principal") or 0, "principal", allow_zero=True)
    interest = money(data.get("interest") or 0, "interest", allow_zero=True)
    if principal + interest <= 0:
        raise ApiError("Enter the principal and/or the interest you paid")
    pay_date = parse_date(data.get("date") or date.today(), "date")
    owed = owed_now(user_id, loan.account_id, pay_date)
    if principal > owed:
        raise ApiError(f"The principal is more than the remaining debt ({owed})")

    note = (data.get("note") or "").strip()
    name = Account.query.get(loan.account_id).name
    p_trx = i_trx = None
    if principal > 0:
        p_trx = Transaction(user_id=user_id, account_id=acct.id, to_account_id=loan.account_id, type="transfer",
                            amount=principal, trx_date=pay_date, note=(note or f"Loan payment: {name}")[:255])
        db.session.add(p_trx)
    if interest > 0:
        i_trx = Transaction(user_id=user_id, account_id=acct.id, type="expense",
                            category_id=_interest_category(user_id).id, amount=interest, trx_date=pay_date,
                            note=(note or f"Loan interest: {name}")[:255])
        db.session.add(i_trx)
    db.session.flush()
    row = LoanPayment(user_id=user_id, loan_id=loan.id, pay_date=pay_date, principal=principal, interest=interest,
                      principal_trx_id=p_trx.id if p_trx else None, interest_trx_id=i_trx.id if i_trx else None)
    db.session.add(row)
    db.session.commit()
    return row


def delete_payment(user_id, payment_id):
    row = LoanPayment.query.filter_by(id=payment_id, user_id=user_id).first()
    if row is None:
        raise ApiError("Payment not found", 404)
    for tid in (row.principal_trx_id, row.interest_trx_id):
        if tid:
            t = Transaction.query.get(tid)
            if t:
                t.is_deleted = True
    db.session.delete(row)
    db.session.commit()


def update_loan(user_id, loan_id, data):
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    acc = Account.query.get(loan.account_id)
    name = (data.get("name", acc.name) or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    for other in Account.query.filter_by(user_id=user_id).all():
        if other.id != acc.id and other.name.strip().lower() == name.lower():
            raise ApiError(f"An account named '{name}' already exists", 409)
    acc.name = name
    if "lender" in data:
        loan.lender = (data["lender"] or "").strip()[:100] or None
    if "monthly_payment" in data:
        loan.monthly_payment = money(data["monthly_payment"] or 0, "monthly payment", allow_zero=True)
    if "interest_percent" in data:
        i = D(data["interest_percent"] or 0)
        if not 0 <= i <= 1000:
            raise ApiError("Interest must be between 0 and 1000 percent per year")
        loan.interest_percent = i
    if "due_day" in data:
        d = int(data["due_day"] or 1)
        if not 1 <= d <= 31:
            raise ApiError("Due day must be between 1 and 31")
        loan.due_day = d
    if "term_months" in data:
        loan.term_months = int(data["term_months"]) if data["term_months"] not in (None, "") else None
    if "note" in data:
        loan.note = (data["note"] or "").strip()[:255] or None
    if "debt_type" in data:
        t = (data["debt_type"] or "cash").strip().lower()
        if t not in ("cash", "asset"):
            raise ApiError("Debt type must be cash or asset")
        loan.debt_type = t
        loan.asset_id = _check_asset(user_id, data.get("asset_id")).id if t == "asset" else None
    db.session.commit()
    return loan


def restore_loan(user_id, loan_id):
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    Account.query.get(loan.account_id).is_active = True
    db.session.commit()


def remove_loan(user_id, loan_id):
    """Hide a loan. Only when nothing is owed (paid off); the history stays."""
    loan = Loan.query.filter_by(id=loan_id, user_id=user_id).first()
    if loan is None:
        raise ApiError("Loan not found", 404)
    if owed_now(user_id, loan.account_id) > 0:
        raise ApiError("You still owe money on this loan. Hide it after it is paid off.")
    Account.query.get(loan.account_id).is_active = False
    db.session.commit()
