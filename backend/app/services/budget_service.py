"""Budget = SUGGESTION (salary x percent) + the amount you actually apply or edit.

- BudgetTemplate holds the percent per main expense category (the suggestion).
- Budget holds the amount for one month. amount is NULL until you apply or type one.
- Spending of subcategories rolls up into their main category.
"""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func

from ..models import Budget, BudgetTemplate, Category, SalarySetting, Transaction, db
from ..utils import CENT, ZERO, ApiError, D, month_bounds, money

WARN_AT = 80  # % of budget used -> "warn"; above 100 -> "over"


def salary_for(user_id, year, month):
    """Salary valid for that month: latest setting effective on/before its last day."""
    _, nxt = month_bounds(year, month)
    last = nxt - timedelta(days=1)
    row = (
        SalarySetting.query.filter(SalarySetting.user_id == user_id, SalarySetting.effective_from <= last)
        .order_by(SalarySetting.effective_from.desc())
        .first()
    )
    if row is None:  # month is before the first salary you entered: use the oldest one
        row = SalarySetting.query.filter_by(user_id=user_id).order_by(SalarySetting.effective_from).first()
    return D(row.amount) if row else ZERO


def current_salary_row(user_id):
    return SalarySetting.query.filter_by(user_id=user_id).order_by(SalarySetting.effective_from.desc()).first()


def set_salary(user_id, amount, effective_from):
    row = SalarySetting.query.filter_by(user_id=user_id, effective_from=effective_from).first()
    if row is None:
        row = SalarySetting(user_id=user_id, effective_from=effective_from, amount=amount)
        db.session.add(row)
    else:
        row.amount = amount
    db.session.commit()
    return row


def spent_by_main(user_id, year, month):
    """{main_category_id: Decimal spent this month}, subcategories rolled up."""
    first, nxt = month_bounds(year, month)
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    rows = (
        db.session.query(Transaction.category_id, func.sum(func.coalesce(Transaction.amount_base, Transaction.amount)))
        .filter(
            Transaction.user_id == user_id,
            Transaction.type == "expense",
            Transaction.is_deleted == False,  # noqa: E712
            Transaction.trx_date >= first,
            Transaction.trx_date < nxt,
        )
        .group_by(Transaction.category_id)
        .all()
    )
    out = {}
    for category_id, total in rows:
        cat = cats.get(category_id)
        root = (cat.parent_id or cat.id) if cat else category_id
        out[root] = out.get(root, ZERO) + D(total)
    return out


def status_for(amount, spent):
    if amount is None or amount <= 0:
        return "none"
    used = spent / amount * 100
    if used > 100:
        return "over"
    if used >= WARN_AT:
        return "warn"
    return "ok"


def month_view(user_id, year, month):
    salary = salary_for(user_id, year, month)
    mains = (
        Category.query.filter_by(user_id=user_id, kind="expense", parent_id=None, is_active=True)
        .order_by(Category.name)
        .all()
    )
    templates = {t.category_id: D(t.percent) for t in BudgetTemplate.query.filter_by(user_id=user_id).all()}
    budgets = {b.category_id: b for b in Budget.query.filter_by(user_id=user_id, year=year, month=month).all()}
    spent = spent_by_main(user_id, year, month)

    rows = []
    for c in mains:
        percent = templates.get(c.id, ZERO)
        suggested = (salary * percent / Decimal(100)).quantize(CENT)
        b = budgets.get(c.id)
        amount = D(b.amount) if (b is not None and b.amount is not None) else None
        s = spent.get(c.id, ZERO)
        rows.append({
            "category_id": c.id,
            "name": c.name,
            "color": c.color,
            "group_tag": c.group_tag,
            "percent": percent,
            "suggested": suggested,
            "amount": amount,
            "applied": amount is not None,
            "spent": s,
            "remaining": (amount - s) if amount is not None else None,
            "used_percent": (s / amount * 100) if (amount is not None and amount > 0) else None,
            "status": status_for(amount, s),
        })
    rows.sort(key=lambda r: (-r["percent"], r["name"]))

    total_percent = sum((r["percent"] for r in rows), ZERO)
    return {
        "year": year,
        "month": month,
        "salary": salary,
        "salary_effective_from": getattr(current_salary_row(user_id), "effective_from", None),
        "total_percent": total_percent,
        "unallocated_percent": Decimal(100) - total_percent,
        "unallocated_amount": (salary * (Decimal(100) - total_percent) / Decimal(100)).quantize(CENT),
        "rows": rows,
        "totals": {
            "suggested": sum((r["suggested"] for r in rows), ZERO),
            "budget": sum((r["amount"] for r in rows if r["amount"] is not None), ZERO),
            "spent": sum(spent.values(), ZERO),
        },
    }


def set_templates(user_id, items):
    """Save the % per main expense category (the suggestion). Total may not exceed 100."""
    mains = {
        c.id for c in Category.query.filter_by(user_id=user_id, kind="expense", parent_id=None, is_active=True).all()
    }
    wanted = {}
    for item in items:
        try:
            category_id = int(item.get("category_id"))
        except (TypeError, ValueError):
            raise ApiError("category_id is invalid")
        if category_id not in mains:
            raise ApiError("Percentages can only be set on main expense categories")
        percent = D(item.get("percent")).quantize(Decimal("0.01"))
        if percent < 0 or percent > 100:
            raise ApiError("Each percentage must be between 0 and 100")
        wanted[category_id] = percent

    existing = {t.category_id: t for t in BudgetTemplate.query.filter_by(user_id=user_id).all()}
    final = {cid: D(t.percent) for cid, t in existing.items() if cid in mains}
    final.update(wanted)
    total = sum((p for p in final.values()), ZERO)
    if total > 100:
        raise ApiError(f"The percentages add up to {total}%. They cannot exceed 100%.")

    for category_id, percent in wanted.items():
        row = existing.get(category_id)
        if percent == 0:
            if row is not None:
                db.session.delete(row)
        elif row is None:
            db.session.add(BudgetTemplate(user_id=user_id, category_id=category_id, percent=percent))
        else:
            row.percent = percent
    db.session.commit()


def _upsert_budget(user_id, year, month, category_id):
    row = Budget.query.filter_by(user_id=user_id, year=year, month=month, category_id=category_id).first()
    if row is None:
        row = Budget(user_id=user_id, year=year, month=month, category_id=category_id, suggested_amount=0)
        db.session.add(row)
    return row


def apply_suggestions(user_id, year, month, category_ids=None, overwrite=False):
    """Copy the suggestion into the budget amount. Existing amounts stay unless overwrite=True."""
    view = month_view(user_id, year, month)
    applied = 0
    for r in view["rows"]:
        if category_ids is not None and r["category_id"] not in category_ids:
            continue
        if r["percent"] <= 0:
            continue
        row = _upsert_budget(user_id, year, month, r["category_id"])
        row.suggested_amount = r["suggested"]  # snapshot of the suggestion at apply time
        if row.amount is None or overwrite:
            row.amount = r["suggested"]
            applied += 1
    db.session.commit()
    return applied


def set_amount(user_id, year, month, category_id, amount):
    """Edit one month's budget amount. amount=None removes it (back to 'not applied')."""
    cat = Category.query.filter_by(id=category_id, user_id=user_id, kind="expense", parent_id=None).first()
    if cat is None:
        raise ApiError("Budgets are set on main expense categories", 404)
    row = _upsert_budget(user_id, year, month, category_id)
    row.amount = None if amount is None else money(amount, "budget amount", allow_zero=True)
    db.session.commit()
    return row
