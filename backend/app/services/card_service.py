"""Credit cards: limit, usage, estimated payment and installment plans (split bills).

A card is an account of type 'credit_card' whose balance is NEGATIVE while you owe money:
  - a purchase is an ordinary expense on the card account (category budgets keep working)
  - paying the card is a transfer from your bank account to the card account
  - net worth subtracts what you owe automatically
The maths lives in card_math.py; this file only loads the numbers from the database.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func

from ..models import Account, CardInstallment, Category, CreditCard, Transaction, db
from ..utils import ZERO, ApiError, D, money, parse_date
from . import card_math
from .balance_service import account_balances
from .card_math import Plan

FEE_CATEGORY = "Credit Card Fees"


# ---------------------------------------------------------------- loading
def owed_now(user_id, account_id, today=None):
    balances = account_balances(user_id, today or date.today())
    return max(ZERO, -D(balances.get(account_id, ZERO)))


def credits_between(user_id, account_id, after, up_to):
    """Payments (transfers in) and refunds (income) on the card in (after, up_to]."""
    base = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.is_deleted == False,  # noqa: E712
        Transaction.trx_date > after,
        Transaction.trx_date <= up_to,
    )
    paid = (
        base.with_entities(func.sum(func.coalesce(Transaction.to_amount, Transaction.amount)))
        .filter(Transaction.type == "transfer", Transaction.to_account_id == account_id).scalar()
    )
    refunds = base.filter(Transaction.type == "income", Transaction.account_id == account_id).scalar()
    return D(paid) + D(refunds)


def _plans_by_card(card_ids):
    """{card_id: [(CardInstallment row, Plan)]}"""
    out = defaultdict(list)
    if not card_ids:
        return out
    rows = CardInstallment.query.filter(CardInstallment.card_id.in_(card_ids)).all()
    ids = [r.transaction_id for r in rows]
    dates = {}
    if ids:
        dates = {t.id: t.trx_date for t in Transaction.query.filter(Transaction.id.in_(ids)).all()}
    for r in rows:
        purchase_date = dates.get(r.transaction_id, r.start_date)
        out[r.card_id].append((r, Plan(r.id, r.principal, r.fee_total, r.months, purchase_date, r.start_date)))
    return out


# ---------------------------------------------------------------- overview
def overview(user_id, today=None, include_hidden=False):
    """Every active card: limit, used, available, this month's estimated payment, next statement."""
    today = today or date.today()
    pairs = (
        db.session.query(CreditCard, Account)
        .join(Account, Account.id == CreditCard.account_id)
        .filter(CreditCard.user_id == user_id, (Account.is_active == True) | (include_hidden == True))  # noqa: E712
        .order_by(Account.name)
        .all()
    )
    plans_by_card = _plans_by_card([c.id for c, _ in pairs])
    cache = {}

    def owed(account_id, as_of):
        if as_of not in cache:
            cache[as_of] = account_balances(user_id, as_of)
        return -D(cache[as_of].get(account_id, ZERO))

    items = []
    for card, acc in pairs:
        s_day, d_day = int(card.statement_day), int(card.due_day)
        entries = plans_by_card.get(card.id, [])
        plans = [p for _, p in entries]
        limit = D(card.credit_limit)
        used = max(ZERO, owed(acc.id, today))

        # the statement that has to be paid THIS month
        closing = card_math.statement_for_month(today, s_day, d_day)
        due_date = card_math.due_date_for(closing, s_day, d_day)
        closed = closing <= today
        credits = credits_between(user_id, acc.id, closing, today) if closed else ZERO
        st = card_math.statement_amount(owed(acc.id, closing), plans, closing, s_day, credits)

        days_to_due = (due_date - today).days
        if not closed:
            status = "open"
        elif st["due"] <= 0:
            status = "paid"
        elif days_to_due < 0:
            status = "overdue"
        elif days_to_due <= 7:
            status = "due_soon"
        else:
            status = "upcoming"

        # the statement after it (a projection from what is recorded so far)
        next_closing = card_math.shift_closing(closing, s_day, 1)
        nxt = card_math.statement_amount(owed(acc.id, next_closing), plans, next_closing, s_day, ZERO)

        forecast = []
        for k in range(6):
            c = card_math.shift_closing(closing, s_day, k)
            forecast.append({
                "closing_date": c,
                "due_date": card_math.due_date_for(c, s_day, d_day),
                "installments": card_math.installments_in(plans, c, s_day),
            })

        active_plans, left = 0, ZERO
        for _, plan in entries:
            future = [a for _, c, a in card_math.schedule(plan, s_day) if c > today]
            if future:
                active_plans += 1
                left += sum(future, ZERO)

        opening = D(acc.opening_balance)
        items.append({
            "id": card.id,
            "account_id": acc.id,
            "name": acc.name,
            "is_hidden": not acc.is_active,
            "credit_limit": limit,
            "statement_day": s_day,
            "due_day": d_day,
            "min_payment_percent": D(card.min_payment_percent),
            "opening_debt": max(ZERO, -opening),
            "used": used,
            "available": limit - used,
            "utilization_percent": (used / limit * 100) if limit > 0 else ZERO,
            "statement": {
                "closing_date": closing,
                "due_date": due_date,
                "cycle_start": card_math.shift_closing(closing, s_day, -1) + timedelta(days=1),
                "is_closed": closed,
                "days_to_due": days_to_due,
                "status": status,
                "amount_billed": st["billed"],
                "installments": st["installments"],
                "other": st["other"],
                "paid": st["paid"],
                "amount_due": st["due"],
                "minimum_due": card_math.minimum_payment(st["due"], card.min_payment_percent),
            },
            "next_statement": {
                "closing_date": next_closing,
                "due_date": card_math.due_date_for(next_closing, s_day, d_day),
                "estimate": nxt["billed"],
                "installments": nxt["installments"],
            },
            "forecast": forecast,
            "active_plans": active_plans,
            "installments_left": left,
        })

    shown = [i for i in items if not i["is_hidden"]]
    totals = {
        "limit": sum((i["credit_limit"] for i in shown), ZERO),
        "used": sum((i["used"] for i in shown), ZERO),
        "available": sum((i["available"] for i in shown), ZERO),
        "estimated_due": sum((i["statement"]["amount_due"] for i in shown), ZERO),
    }
    return {"items": items, "totals": totals}


# ---------------------------------------------------------------- installment plans
def _category_labels(user_id):
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}

    def label(category_id):
        cat = cats.get(category_id)
        if cat is None:
            return None
        parent = cats.get(cat.parent_id) if cat.parent_id else None
        return f"{parent.name} › {cat.name}" if parent else cat.name

    return label


def eligible_purchases(user_id, card_id):
    """Recent expenses and cash advances (transfers OUT of the card) that are not split yet."""
    card = CreditCard.query.filter_by(id=card_id, user_id=user_id).first()
    if card is None:
        raise ApiError("Credit card not found", 404)
    taken = set()
    for r in CardInstallment.query.filter_by(user_id=user_id).all():
        taken.add(r.transaction_id)
        if r.fee_transaction_id:
            taken.add(r.fee_transaction_id)
    rows = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.account_id == card.account_id,
            Transaction.type.in_(("expense", "transfer")),
            Transaction.is_deleted == False,  # noqa: E712
        )
        .order_by(Transaction.trx_date.desc(), Transaction.id.desc())
        .limit(150)
        .all()
    )
    label = _category_labels(user_id)
    return [
        {"id": t.id, "trx_date": t.trx_date, "amount": t.amount, "note": t.note, "type": t.type,
         "category_label": label(t.category_id) if t.type == "expense" else "Cash advance / transfer"}
        for t in rows
        if t.id not in taken
    ]


def build_plan(user_id, data):
    """Validate a request and work out the plan. Saves nothing (used by preview and create)."""
    try:
        trx_id = int(data.get("transaction_id"))
    except (TypeError, ValueError):
        raise ApiError("Choose the purchase to split")
    trx = Transaction.query.filter_by(id=trx_id, user_id=user_id, is_deleted=False).first()
    if trx is None or trx.type not in ("expense", "transfer"):
        raise ApiError("Purchase not found", 404)
    card = CreditCard.query.filter_by(user_id=user_id, account_id=trx.account_id).first()
    if card is None:
        raise ApiError("This purchase was not paid with a credit card")
    if CardInstallment.query.filter(
        (CardInstallment.transaction_id == trx.id) | (CardInstallment.fee_transaction_id == trx.id)
    ).first():
        raise ApiError("This purchase is already split into installments")

    principal = money(data.get("split_amount") or trx.amount, "amount to split")
    if principal > D(trx.amount):
        raise ApiError(f"You can split at most {D(trx.amount):,.2f} of this purchase")
    try:
        months = int(data.get("months"))
    except (TypeError, ValueError):
        raise ApiError("Choose the number of months")
    if not 2 <= months <= 60:
        raise ApiError("Months must be between 2 and 60")

    monthly_raw = data.get("monthly_amount")
    monthly = None if monthly_raw in (None, "") else money(monthly_raw, "monthly amount")
    interest = D(data.get("interest_percent") or 0)
    if not 0 <= interest <= 100:
        raise ApiError("Interest must be between 0 and 100 percent per month")
    admin_fee = money(data.get("admin_fee") or 0, "admin fee", allow_zero=True)
    start = parse_date(data.get("start_date") or date.today(), "split date")
    if start < trx.trx_date:
        raise ApiError("The split date cannot be before the purchase date")

    fee_total = card_math.compute_fee(principal, months, interest, admin_fee, monthly)
    description = (data.get("description") or trx.note or "Card purchase").strip()[:255]
    values = {
        "principal": principal,
        "months": months,
        "interest_percent": ZERO if monthly is not None else interest,
        "admin_fee": ZERO if monthly is not None else admin_fee,
        "fee_total": fee_total,
        "start_date": start,
        "description": description,
    }
    plan = Plan(None, principal, fee_total, months, trx.trx_date, start)
    return trx, card, values, plan


def preview_dict(card, plan):
    sched = card_math.schedule(plan, card.statement_day)
    return {
        "principal": D(plan.principal),
        "fee_total": D(plan.fee_total),
        "total": D(plan.principal) + D(plan.fee_total),
        "months": int(plan.months),
        "monthly": sched[0][2],
        "schedule": [
            {
                "k": k,
                "closing_date": c,
                "due_date": card_math.due_date_for(c, card.statement_day, card.due_day),
                "amount": a,
            }
            for k, c, a in sched
        ],
    }


def _fee_category(user_id):
    cat = Category.query.filter_by(user_id=user_id, kind="expense", parent_id=None, name=FEE_CATEGORY).first()
    if cat is None:
        cat = Category(user_id=user_id, kind="expense", name=FEE_CATEGORY, group_tag="need", color="#64748b")
        db.session.add(cat)
        db.session.flush()
    elif not cat.is_active:
        cat.is_active = True
    return cat


def create_plan(user_id, data):
    """Save the plan. Interest/fees become one expense on the card so the balance stays correct."""
    trx, card, values, plan = build_plan(user_id, data)
    row = CardInstallment(user_id=user_id, card_id=card.id, transaction_id=trx.id, **values)
    db.session.add(row)
    db.session.flush()
    if values["fee_total"] > 0:
        fee_trx = Transaction(
            user_id=user_id,
            account_id=card.account_id,
            type="expense",
            category_id=_fee_category(user_id).id,
            amount=values["fee_total"],
            trx_date=values["start_date"],
            note=f"Installment interest/fees: {values['description']}"[:255],
        )
        db.session.add(fee_trx)
        db.session.flush()
        row.fee_transaction_id = fee_trx.id
    db.session.commit()
    return row, preview_dict(card, plan)


def delete_plan(user_id, plan_id):
    row = CardInstallment.query.filter_by(id=plan_id, user_id=user_id).first()
    if row is None:
        raise ApiError("Installment plan not found", 404)
    if row.fee_transaction_id:
        fee = db.session.get(Transaction, row.fee_transaction_id)
        if fee is not None:
            fee.is_deleted = True
            fee.import_hash = None
    db.session.delete(row)
    db.session.commit()


def plans_list(user_id, card_id=None, today=None):
    today = today or date.today()
    q = CardInstallment.query.filter_by(user_id=user_id)
    if card_id:
        q = q.filter_by(card_id=card_id)
    rows = q.order_by(CardInstallment.start_date.desc(), CardInstallment.id.desc()).all()
    cards = {c.id: c for c in CreditCard.query.filter_by(user_id=user_id).all()}
    names = {a.id: a.name for a in Account.query.filter_by(user_id=user_id).all()}

    items = []
    for r in rows:
        card = cards.get(r.card_id)
        if card is None:
            continue
        plan = Plan(r.id, r.principal, r.fee_total, r.months, r.start_date, r.start_date)
        sched = card_math.schedule(plan, card.statement_day)
        billed = [x for x in sched if x[1] <= today]
        remaining = [x for x in sched if x[1] > today]
        items.append({
            "id": r.id,
            "card_id": card.id,
            "card_name": names.get(card.account_id),
            "transaction_id": r.transaction_id,
            "description": r.description,
            "principal": D(r.principal),
            "fee_total": D(r.fee_total),
            "total": D(r.principal) + D(r.fee_total),
            "months": int(r.months),
            "monthly": sched[0][2],
            "start_date": r.start_date,
            "billed_count": len(billed),
            "remaining_count": len(remaining),
            "remaining_amount": sum((x[2] for x in remaining), ZERO),
            "finished": not remaining,
            "schedule": [
                {
                    "k": k,
                    "closing_date": c,
                    "due_date": card_math.due_date_for(c, card.statement_day, card.due_day),
                    "amount": a,
                    "billed": c <= today,
                }
                for k, c, a in sched
            ],
        })
    return items


# ---------------------------------------------------------------- credit limit check
def card_usage(user_id, account_ids):
    """{account_id: (owed, limit, name)} for those ids that are credit cards (all dates counted)."""
    ids = [i for i in set(account_ids) if i]
    if not ids:
        return {}
    pairs = (
        db.session.query(CreditCard, Account).join(Account, Account.id == CreditCard.account_id)
        .filter(CreditCard.user_id == user_id, CreditCard.account_id.in_(ids)).all()
    )
    if not pairs:
        return {}
    balances = account_balances(user_id)
    return {
        acc.id: (max(ZERO, -D(balances.get(acc.id, ZERO))), D(card.credit_limit), acc.name) for card, acc in pairs
    }


def enforce_limit(user_id, before, account_ids, confirmed=False):
    """Call after the change was flushed (not committed). `before` = card_usage() from before the change.
    Raises ApiError(code='over_limit') when a card goes over its limit because of this change."""
    if confirmed:
        return
    for acc_id, (owed, limit, name) in card_usage(user_id, account_ids).items():
        was = before.get(acc_id, (ZERO, limit, name))[0]
        if owed > limit and owed > was:
            db.session.rollback()
            raise ApiError(
                f"This would put '{name}' over its credit limit: you would owe {owed:,.0f} of a {limit:,.0f} limit "
                f"(over by {owed - limit:,.0f}).",
                409, code="over_limit",
            )
