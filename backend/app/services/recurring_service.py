"""Fixed (recurring) income and expenses: posting due items and showing what is coming."""
from datetime import date, timedelta
from decimal import Decimal

from ..models import Account, Category, RecurringRule, Transaction, db
from ..utils import ZERO, ApiError, D, next_due
from . import fx_service


def advance(rule):
    """Move the rule to its next due date; switch it off after its end date."""
    rule.next_due_date = next_due(rule.frequency, rule.day_of_month, rule.month_of_year, rule.next_due_date)
    if rule.end_date and rule.next_due_date > rule.end_date:
        rule.is_active = False


def post_occurrence(rule, user_id, trx_date):
    """Create the real transaction for one occurrence of a rule (does not commit)."""
    trx = Transaction(
        user_id=user_id,
        account_id=rule.account_id,
        to_account_id=rule.to_account_id if rule.kind == "transfer" else None,
        type=rule.kind,
        category_id=rule.category_id,
        amount=rule.amount,
        trx_date=trx_date,
        note=f"[Fixed] {rule.name}",
        recurring_rule_id=rule.id,
    )
    acc = db.session.get(Account, rule.account_id)
    cur = (acc.currency_code or "IDR").upper() if acc is not None else "IDR"
    try:
        if rule.kind == "transfer":
            dst = db.session.get(Account, rule.to_account_id)
            dcur = (dst.currency_code or "IDR").upper() if dst is not None else cur
            if dcur != cur:  # money changes currency: the amount that arrives comes from your saved rates
                trx.to_amount = fx_service.convert(user_id, rule.amount, cur, dcur, trx_date)
        elif cur != fx_service.base_currency(user_id):
            trx.amount_base = fx_service.to_base(user_id, rule.amount, cur, trx_date)
    except ApiError:
        pass  # no rate yet: counted 1:1 until you add one on the Currencies page
    db.session.add(trx)
    return trx


def generate_due(user_id, up_to=None):
    """Post every auto-post rule that is due. Safe to call many times (idempotent)."""
    up_to = up_to or date.today()
    created = 0
    rules = RecurringRule.query.filter_by(user_id=user_id, is_active=True, auto_post=True).all()
    for rule in rules:
        guard = 0
        while rule.is_active and rule.next_due_date <= up_to and guard < 600:
            guard += 1
            already = Transaction.query.filter(
                Transaction.recurring_rule_id == rule.id,
                Transaction.trx_date == rule.next_due_date,
                Transaction.is_deleted == False,  # noqa: E712
            ).first()
            if already is None:
                post_occurrence(rule, user_id, rule.next_due_date)
                created += 1
            advance(rule)
    db.session.commit()
    return created


def name_maps(user_id):
    cats = {c.id: c.name for c in Category.query.filter_by(user_id=user_id).all()}
    accs = {a.id: a.name for a in Account.query.filter_by(user_id=user_id).all()}
    return cats, accs


def rule_dict(rule, cats, accs, today=None):
    today = today or date.today()
    days_left = (rule.next_due_date - today).days
    if days_left < 0:
        status = "overdue"
    elif days_left <= 7:
        status = "due_soon"
    else:
        status = "scheduled"
    return {
        "id": rule.id,
        "name": rule.name,
        "kind": rule.kind,
        "category_id": rule.category_id,
        "category_name": cats.get(rule.category_id),
        "account_id": rule.account_id,
        "account_name": accs.get(rule.account_id),
        "to_account_id": rule.to_account_id,
        "to_account_name": accs.get(rule.to_account_id) if rule.to_account_id else None,
        "amount": rule.amount,
        "frequency": rule.frequency,
        "day_of_month": rule.day_of_month,
        "month_of_year": rule.month_of_year,
        "start_date": rule.start_date,
        "end_date": rule.end_date,
        "next_due_date": rule.next_due_date,
        "days_left": days_left,
        "status": status,
        "auto_post": rule.auto_post,
        "is_active": rule.is_active,
    }


def upcoming(user_id, days=30, kind="expense", today=None):
    """Active rules due within `days` (overdue ones included), soonest first."""
    today = today or date.today()
    cats, accs = name_maps(user_id)
    rules = (
        RecurringRule.query.filter_by(user_id=user_id, is_active=True, kind=kind)
        .filter(RecurringRule.next_due_date <= today + timedelta(days=days))
        .order_by(RecurringRule.next_due_date)
        .all()
    )
    return [rule_dict(r, cats, accs, today) for r in rules]


def equivalents(rules):
    """What the active EXPENSE rules cost per month and per year."""
    monthly = yearly = ZERO
    for r in rules:
        if not r.is_active or r.kind != "expense":
            continue
        amount = D(r.amount)
        if r.frequency == "monthly":
            monthly += amount
            yearly += amount * 12
        else:
            yearly += amount
            monthly += amount / Decimal(12)
    return monthly.quantize(Decimal("0.01")), yearly.quantize(Decimal("0.01"))
