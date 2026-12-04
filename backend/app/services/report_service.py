"""Numbers for the charts. Asset buys/sells are NOT income or expense, so they never show up
in income/expense totals; they appear as 'invested' and in net worth instead."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func

from ..models import Account, Category, Transaction, db
from ..utils import ZERO, D, add_months, last_day, month_bounds
from . import asset_service, budget_service, recurring_service
from .balance_service import account_balances

ACCOUNT_TYPE_LABELS = {"cash": "Cash", "bank": "Bank", "savings": "Savings", "ewallet": "E-wallet"}


def _live(q):
    return q.filter(Transaction.is_deleted == False)  # noqa: E712


def summary(user_id, year, month):
    first, nxt = month_bounds(year, month)
    rows = _live(
        db.session.query(Transaction.type, func.sum(Transaction.amount)).filter(
            Transaction.user_id == user_id, Transaction.trx_date >= first, Transaction.trx_date < nxt
        )
    ).group_by(Transaction.type).all()
    totals = {t: D(v) for t, v in rows}
    income, expense = totals.get("income", ZERO), totals.get("expense", ZERO)
    net = income - expense
    return {
        "year": year,
        "month": month,
        "income": income,
        "expense": expense,
        "net": net,
        "savings_rate": (net / income * 100) if income > 0 else None,
        "asset_invested": totals.get("asset_buy", ZERO) - totals.get("asset_sell", ZERO),
    }


def by_category(user_id, year, month, kind="expense"):
    """Totals per main category with a subcategory breakdown, biggest first."""
    first, nxt = month_bounds(year, month)
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    rows = _live(
        db.session.query(Transaction.category_id, func.sum(Transaction.amount)).filter(
            Transaction.user_id == user_id,
            Transaction.type == kind,
            Transaction.trx_date >= first,
            Transaction.trx_date < nxt,
        )
    ).group_by(Transaction.category_id).all()

    groups = {}
    for category_id, total in rows:
        cat = cats.get(category_id)
        if cat is None:
            continue
        root_id = cat.parent_id or cat.id
        root = cats.get(root_id, cat)
        g = groups.setdefault(root_id, {
            "category_id": root_id, "name": root.name, "color": root.color,
            "total": ZERO, "direct": ZERO, "children": [],
        })
        total = D(total)
        g["total"] += total
        if cat.parent_id:
            g["children"].append({"category_id": cat.id, "name": cat.name, "total": total})
        else:
            g["direct"] += total

    result = sorted(groups.values(), key=lambda g: g["total"], reverse=True)
    grand = sum((g["total"] for g in result), ZERO)
    for g in result:
        g["percent"] = (g["total"] / grand * 100) if grand > 0 else ZERO
        g["children"].sort(key=lambda c: c["total"], reverse=True)
    return {"total": grand, "items": result}


def by_group(user_id, year, month):
    """Expense split by need / want / saving (a sub-category inherits its main category's tag)."""
    first, nxt = month_bounds(year, month)
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    rows = _live(
        db.session.query(Transaction.category_id, func.sum(Transaction.amount)).filter(
            Transaction.user_id == user_id,
            Transaction.type == "expense",
            Transaction.trx_date >= first,
            Transaction.trx_date < nxt,
        )
    ).group_by(Transaction.category_id).all()
    out = defaultdict(lambda: ZERO)
    for category_id, total in rows:
        cat = cats.get(category_id)
        root = cats.get(cat.parent_id) if (cat and cat.parent_id) else cat
        tag = (cat.group_tag if cat else None) or (root.group_tag if root else None) or "untagged"
        out[tag] += D(total)
    return [{"group": k, "total": v} for k, v in sorted(out.items())]


def monthly_trend(user_id, months=12):
    """Income vs expense for the last N months (including the current one)."""
    today = date.today()
    sy, sm = add_months(today.year, today.month, -(months - 1))
    start = date(sy, sm, 1)
    _, end = month_bounds(today.year, today.month)

    buckets = {}
    for k in range(months):
        y, m = add_months(sy, sm, k)
        buckets[(y, m)] = {"year": y, "month": m, "income": ZERO, "expense": ZERO}

    rows = _live(
        db.session.query(Transaction.trx_date, Transaction.type, func.sum(Transaction.amount)).filter(
            Transaction.user_id == user_id,
            Transaction.trx_date >= start,
            Transaction.trx_date < end,
            Transaction.type.in_(("income", "expense")),
        )
    ).group_by(Transaction.trx_date, Transaction.type).all()
    for d, ttype, total in rows:
        b = buckets.get((d.year, d.month))
        if b is not None:
            b[ttype] += D(total)

    out = []
    for b in buckets.values():
        b["net"] = b["income"] - b["expense"]
        b["label"] = f"{b['year']}-{b['month']:02d}"
        out.append(b)
    return out


def net_worth(user_id):
    """Accounts + assets (at their latest price) and where the money is allocated."""
    balances = account_balances(user_id)
    accounts = Account.query.filter_by(user_id=user_id, is_active=True).order_by(Account.type, Account.name).all()
    account_rows = [
        {"id": a.id, "name": a.name, "type": a.type, "balance": balances.get(a.id, ZERO)} for a in accounts
    ]
    cash_total = sum((r["balance"] for r in account_rows), ZERO)

    held = [p for p in asset_service.positions(user_id) if p["quantity"] > 0]
    assets_total = sum((p["market_value"] for p in held), ZERO)

    allocation = defaultdict(lambda: ZERO)
    for r in account_rows:
        allocation[ACCOUNT_TYPE_LABELS.get(r["type"], r["type"])] += r["balance"]
    for p in held:
        allocation[p["asset_type"]] += p["market_value"]

    return {
        "accounts": account_rows,
        "cash_total": cash_total,
        "assets_total": assets_total,
        "net_worth": cash_total + assets_total,
        "assets": held,
        "allocation": [{"label": k, "value": v} for k, v in allocation.items() if v > 0],
    }


def net_worth_trend(user_id, months=12):
    """Month-end net worth (accounts + assets at that date's price)."""
    today = date.today()
    data = asset_service.load_asset_data(user_id)
    out = []
    for k in range(months - 1, -1, -1):
        y, m = add_months(today.year, today.month, -k)
        as_of = min(date(y, m, last_day(y, m)), today)
        cash = sum(account_balances(user_id, as_of).values(), ZERO)
        assets = sum(
            (p["market_value"] for p in asset_service.positions(user_id, as_of, data) if p["quantity"] > 0), ZERO
        )
        out.append({"label": f"{y}-{m:02d}", "cash": cash, "assets": assets, "net_worth": cash + assets})
    return out


def dashboard(user_id, year, month):
    py, pm = add_months(year, month, -1)
    budget = budget_service.month_view(user_id, year, month)
    return {
        "year": year,
        "month": month,
        "summary": summary(user_id, year, month),
        "previous": summary(user_id, py, pm),
        "by_category": by_category(user_id, year, month),
        "by_group": by_group(user_id, year, month),
        "trend": monthly_trend(user_id, 12),
        "net_worth": net_worth(user_id),
        "net_worth_trend": net_worth_trend(user_id, 12),
        "budget": {
            "salary": budget["salary"],
            "totals": budget["totals"],
            "alerts": [r for r in budget["rows"] if r["status"] in ("warn", "over")],
        },
        "upcoming": recurring_service.upcoming(user_id, 30),
    }
