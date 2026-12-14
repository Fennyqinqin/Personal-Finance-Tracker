"""Cash outlook for the current month: what is left of the income after what is already
spent and what is still going to be paid (fixed expenses, credit card bills, debt installments).

It is a CASH-FLOW view: purchases made with a credit card are NOT counted when they are
bought, they are counted when the card bill is paid. This avoids counting them twice."""
from datetime import date, timedelta

from sqlalchemy import func

from ..models import Account, Category, RecurringRule, Transaction, db
from ..utils import CENT, ZERO, D, add_months, month_bounds, next_due, occurrence_date
from . import budget_service, card_service, fx_service, loan_service
from .balance_service import account_balances

BASE_AMOUNT = func.coalesce(Transaction.amount_base, Transaction.amount)
DEBT_TYPES = ("credit_card", "loan", "receivable")
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def _base(user_id, amount, currency, on_date):
    """amount in `currency` -> base currency (unconverted if no exchange rate is saved yet)."""
    try:
        return fx_service.to_base(user_id, amount, currency, on_date)
    except Exception:  # no_rate: better to show the number than to fail the whole dashboard
        return D(amount)


def _item(kind, label, due, amount, **extra):
    row = {"kind": kind, "label": label, "due_date": due, "amount": D(amount)}
    row.update(extra)
    return row


def _occurrences(rule, upto):
    """Due dates of a recurring rule from its next due date up to `upto` (overdue ones included)."""
    due, guard = rule.next_due_date, 0
    while due <= upto and guard < 48:
        if rule.end_date is None or due <= rule.end_date:
            yield due
        due = next_due(rule.frequency, rule.day_of_month, rule.month_of_year, due)
        guard += 1


def reference_day(anchor, real_today=None):
    """The 'as of' day for a period that ends on `anchor`: today if that is the same month, else the anchor."""
    real_today = real_today or date.today()
    anchor = anchor or real_today
    return real_today if (anchor.year, anchor.month) == (real_today.year, real_today.month) else anchor


FORECAST_DAYS = 90  # how far back the everyday-spending average looks
NOT_EVERYDAY = ("loan interest", "credit card fees")  # created by debts / card installments, already in the lists


def everyday_average(user_id, real_today):
    """Average cash spent per day on everyday things (food, fuel...), over the last FORECAST_DAYS days.

    Left out: card purchases (they come back as the card bill), recurring items (listed one by one),
    and debt interest / card fees. Returns (average per day, number of days it is based on)."""
    start = real_today - timedelta(days=FORECAST_DAYS)
    skip_cats = {c.id for c in Category.query.filter_by(user_id=user_id).all() if (c.name or "").strip().lower() in NOT_EVERYDAY}
    locked = loan_service.locked_transaction_ids(user_id)
    card_ids = {a.id for a in Account.query.filter_by(user_id=user_id, type="credit_card").all()}
    total, first_day = ZERO, None
    for t in Transaction.query.filter(
        Transaction.user_id == user_id, Transaction.type == "expense", Transaction.is_deleted == False,  # noqa: E712
        Transaction.trx_date > start, Transaction.trx_date <= real_today, Transaction.recurring_rule_id.is_(None),
    ).all():
        if t.account_id in card_ids or t.category_id in skip_cats or t.id in locked:
            continue
        total += D(t.amount_base if t.amount_base is not None else t.amount)
        first_day = t.trx_date if first_day is None or t.trx_date < first_day else first_day
    if first_day is None:
        return ZERO, 0
    days = max(14, min(FORECAST_DAYS, (real_today - first_day).days + 1))  # short history: not fewer than 14 days
    return (total / days).quantize(CENT), days


def outlook(user_id, anchor=None):
    """Cash outlook for the month of `anchor` (default today) and the month after it."""
    real_today = date.today()
    today = reference_day(anchor, real_today)  # 'as of' day used for statements, balances, installments
    is_current = (today.year, today.month) == (real_today.year, real_today.month)
    first, nxt = month_bounds(today.year, today.month)
    month_end = nxt - timedelta(days=1)

    accounts = {a.id: a for a in Account.query.filter_by(user_id=user_id).all()}

    # ---- already happened this month
    income_actual = cash_spent = ZERO
    rows = (
        db.session.query(Transaction.type, Account.type, func.sum(BASE_AMOUNT))
        .join(Account, Account.id == Transaction.account_id)
        .filter(Transaction.user_id == user_id, Transaction.is_deleted == False,  # noqa: E712
                Transaction.trx_date >= first, Transaction.trx_date < nxt,
                Transaction.type.in_(("income", "expense")))
        .group_by(Transaction.type, Account.type).all()
    )
    for ttype, acc_type, total in rows:
        if ttype == "income":
            income_actual += D(total)
        elif acc_type != "credit_card":  # card purchases are counted when the bill is paid
            cash_spent += D(total)

    committed_paid = ZERO  # money moved to cards / debts / lent out
    for t in Transaction.query.filter(
        Transaction.user_id == user_id, Transaction.type == "transfer", Transaction.is_deleted == False,  # noqa: E712
        Transaction.trx_date >= first, Transaction.trx_date < nxt,
    ).all():
        src, dst = accounts.get(t.account_id), accounts.get(t.to_account_id)
        if src is None or dst is None or dst.type not in DEBT_TYPES or src.type in DEBT_TYPES:
            continue
        committed_paid += _base(user_id, t.amount, src.currency_code, t.trx_date)

    salary = budget_service.salary_for(user_id, today.year, today.month)
    income = max(salary, income_actual)

    # ---- still to pay this month
    items = []
    loan_accounts_planned = set()

    ny, nm = add_months(today.year, today.month, 1)
    nfirst, nnxt = month_bounds(ny, nm)
    next_end = nnxt - timedelta(days=1)
    next_items = []

    rules = RecurringRule.query.filter_by(user_id=user_id, is_active=True).filter(
        RecurringRule.kind.in_(("expense", "transfer")), RecurringRule.next_due_date <= next_end).all()
    for r in rules:
        src = accounts.get(r.account_id)
        dst = accounts.get(r.to_account_id) if r.to_account_id else None
        if r.kind == "transfer":
            if dst is None or dst.type not in ("loan", "receivable"):
                continue  # savings moves are not spending; a card payment is covered by the card bill
            if dst.type == "loan":
                loan_accounts_planned.add(dst.id)
        cur = src.currency_code if src else None
        for due in _occurrences(r, next_end):
            if due < first and not (is_current and due < real_today):
                continue  # an old occurrence: only relevant as 'overdue' in the current month
            row = _item(
                "fixed" if r.kind == "expense" else "transfer", r.name, due,
                _base(user_id, r.amount, cur, due) if cur else D(r.amount), overdue=due < real_today,
            )
            (items if due <= month_end else next_items).append(row)

    cards = card_service.overview(user_id, today)["items"]
    for c in cards:
        if c["is_hidden"]:
            continue
        st = c["statement"]
        if st["amount_due"] > 0 and st["due_date"] <= month_end:
            items.append(_item("card", f"{c['name']} bill", st["due_date"], st["amount_due"],
                               overdue=st["due_date"] < real_today, minimum=st["minimum_due"]))
        ns = c["next_statement"]
        if ns["estimate"] > 0 and month_end < ns["due_date"] <= next_end:
            next_items.append(_item("card", f"{c['name']} bill (estimate)", ns["due_date"], ns["estimate"]))

    for l in loan_service.overview(user_id, today)["items"]:
        if l["is_hidden"] or l["is_closed"] or l["account_id"] in loan_accounts_planned or l["monthly_payment"] <= 0:
            continue
        if l["paid_this_month"]:
            next_items.append(_item("loan", f"{l['name']} installment", occurrence_date(ny, nm, l["due_day"]),
                                    min(l["monthly_payment"], l["owed"])))
            continue
        due = occurrence_date(today.year, today.month, l["due_day"])
        this_amount = min(l["monthly_payment"], l["owed"])
        items.append(_item("loan", f"{l['name']} installment", due, this_amount, overdue=due < real_today))
        if l["owed"] - this_amount > 0:
            next_items.append(_item("loan", f"{l['name']} installment", occurrence_date(ny, nm, l["due_day"]),
                                    min(l["monthly_payment"], l["owed"] - this_amount)))

    items.sort(key=lambda i: (i["due_date"], i["label"]))
    upcoming_total = sum((i["amount"] for i in items), ZERO)
    remaining = income - cash_spent - committed_paid - upcoming_total

    next_items.sort(key=lambda i: (i["due_date"], i["label"]))
    next_total = sum((i["amount"] for i in next_items), ZERO)
    next_income = budget_service.salary_for(user_id, ny, nm)

    # ---- everyday spending forecast (food, fuel... that no list above knows about yet)
    daily, basis = everyday_average(user_id, real_today)
    if is_current:
        days_left = (month_end - real_today).days
    elif first > real_today:
        days_left = (month_end - first).days + 1  # a future month: all of its days
    else:
        days_left = 0  # a past month is over
    next_days = (next_end - nfirst).days + 1
    forecast_this = (daily * days_left).quantize(CENT)
    forecast_next = (daily * next_days).quantize(CENT)

    # ---- money you have right now in bank and cash accounts (as of the reference day)
    balances = account_balances(user_id, today)
    liquid = []
    for a in accounts.values():
        if a.is_active and a.type in ("bank", "cash"):
            native = D(balances.get(a.id, ZERO))
            liquid.append({"id": a.id, "name": a.name, "type": a.type, "currency": a.currency_code, "balance": native,
                           "balance_base": _base(user_id, native, a.currency_code, today)})
    liquid.sort(key=lambda r: (r["type"], r["name"]))
    liquid_total = sum((r["balance_base"] for r in liquid), ZERO)
    after_this = liquid_total - upcoming_total
    after_next = after_this + next_income - next_total

    return {
        "liquid": {"accounts": liquid, "total": liquid_total, "after_this_month": after_this,
                   "after_next_month": after_next,
                   "after_this_month_forecast": after_this - forecast_this,
                   "after_next_month_forecast": after_next - forecast_next},
        "month_label": f"{MONTHS[today.month - 1]} {today.year}",
        "salary": salary, "income_received": income_actual, "income": income,
        "cash_spent": cash_spent, "committed_paid": committed_paid,
        "upcoming": items, "upcoming_total": upcoming_total,
        "remaining": remaining, "is_over": remaining < 0,
        "forecast": {
            "daily_average": daily, "basis_days": basis, "days_left": days_left,
            "amount": forecast_this, "remaining_after": remaining - forecast_this,
            "is_over": remaining - forecast_this < 0,
        },
        "next_month": {
            "label": f"{MONTHS[nm - 1]} {ny}", "items": next_items, "total": next_total,
            "income": next_income, "remaining": next_income - next_total, "is_over": next_income - next_total < 0,
            "forecast": forecast_next, "remaining_after": next_income - next_total - forecast_next,
            "is_over_after": next_income - next_total - forecast_next < 0,
        },
    }
