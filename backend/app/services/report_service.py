"""Numbers for the charts. Asset buys/sells are NOT income or expense, so they never show up
in income/expense totals; they appear as 'invested' and in net worth instead."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func

from ..models import Account, Category, Transaction, db
from ..utils import ZERO, D, add_months, last_day, month_bounds, previous_span
from . import asset_service, budget_service, card_service, fx_service, goal_service, loan_service, outlook_service, recurring_service
from .balance_service import account_balances

ACCOUNT_TYPE_LABELS = {
    "cash": "Cash", "bank": "Bank", "savings": "Savings", "ewallet": "E-wallet", "receivable": "Lent to others", "credit_card": "Credit card", "loan": "Loan",
}


# income/expense value in the base currency (foreign amounts were converted when they were saved)
BASE_AMOUNT = func.coalesce(Transaction.amount_base, Transaction.amount)


def _live(q):
    return q.filter(Transaction.is_deleted == False)  # noqa: E712


def summary(user_id, first, nxt):
    """Totals for first <= date < nxt."""
    rows = _live(
        db.session.query(Transaction.type, func.sum(BASE_AMOUNT)).filter(
            Transaction.user_id == user_id, Transaction.trx_date >= first, Transaction.trx_date < nxt
        )
    ).group_by(Transaction.type).all()
    totals = {t: D(v) for t, v in rows}
    income, expense = totals.get("income", ZERO), totals.get("expense", ZERO)
    net = income - expense
    return {
        "start": first,
        "end": nxt - timedelta(days=1),
        "income": income,
        "expense": expense,
        "net": net,
        "savings_rate": (net / income * 100) if income > 0 else None,
        "asset_invested": totals.get("asset_buy", ZERO) - totals.get("asset_sell", ZERO),
    }


def by_category(user_id, first, nxt, kind="expense"):
    """Totals per main category with a subcategory breakdown, biggest first."""
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    rows = _live(
        db.session.query(Transaction.category_id, func.sum(BASE_AMOUNT)).filter(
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


def by_group(user_id, first, nxt):
    """Expense split by need / want / saving (a sub-category inherits its main category's tag)."""
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    rows = _live(
        db.session.query(Transaction.category_id, func.sum(BASE_AMOUNT)).filter(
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


def monthly_trend(user_id, months=12, end=None):
    """Income vs expense for the last N months up to `end` (a date; default today)."""
    today = end or date.today()
    sy, sm = add_months(today.year, today.month, -(months - 1))
    start = date(sy, sm, 1)
    _, end = month_bounds(today.year, today.month)

    buckets = {}
    for k in range(months):
        y, m = add_months(sy, sm, k)
        buckets[(y, m)] = {"year": y, "month": m, "income": ZERO, "expense": ZERO}

    rows = _live(
        db.session.query(Transaction.trx_date, Transaction.type, func.sum(BASE_AMOUNT)).filter(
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


def net_worth(user_id, as_of=None):
    """Accounts + assets (at their latest price on/before as_of) and where the money is allocated."""
    balances = account_balances(user_id, as_of)
    accounts = Account.query.filter_by(user_id=user_id, is_active=True).order_by(Account.type, Account.name).all()
    currencies = fx_service.currency_map(user_id)
    account_rows = []
    for a in accounts:
        native = balances.get(a.id, ZERO)
        account_rows.append({
            "id": a.id, "name": a.name, "type": a.type, "currency": currencies.get(a.id, "IDR"), "balance": native,
            "balance_base": fx_service.total_in_base(user_id, {a.id: native}, as_of, currencies),
        })
    cash_total = sum((r["balance_base"] for r in account_rows), ZERO)

    held = [p for p in asset_service.positions(user_id, as_of) if p["quantity"] > 0]
    assets_total = sum((p["market_value_base"] for p in held), ZERO)

    allocation = defaultdict(lambda: ZERO)
    for r in account_rows:
        allocation[ACCOUNT_TYPE_LABELS.get(r["type"], r["type"])] += r["balance_base"]
    for p in held:
        allocation[p["asset_type"]] += p["market_value_base"]

    return {
        "accounts": account_rows,
        "cash_total": cash_total,
        "assets_total": assets_total,
        "net_worth": cash_total + assets_total,
        "assets": held,
        "allocation": [{"label": k, "value": v} for k, v in allocation.items() if v > 0],
    }


def net_worth_trend(user_id, months=12, end=None):
    """Month-end net worth (accounts + assets at that date's price) for the months up to `end`."""
    today = min(end or date.today(), date.today())
    data = asset_service.load_asset_data(user_id)
    currencies = fx_service.currency_map(user_id)
    out = []
    for k in range(months - 1, -1, -1):
        y, m = add_months(today.year, today.month, -k)
        as_of = min(date(y, m, last_day(y, m)), today)
        cash = fx_service.total_in_base(user_id, account_balances(user_id, as_of), as_of, currencies)
        assets = sum(
            (p["market_value_base"] for p in asset_service.positions(user_id, as_of, data) if p["quantity"] > 0), ZERO
        )
        out.append({"label": f"{y}-{m:02d}", "cash": cash, "assets": assets, "net_worth": cash + assets})
    return out


def _goals_or_empty(user_id, ref):
    """Goals are an extra: if something is wrong with them the rest of the dashboard must still load."""
    try:
        return goal_service.overview(user_id, ref)
    except Exception:  # noqa: BLE001
        from flask import current_app

        db.session.rollback()
        current_app.logger.exception("Savings goals could not be loaded for the dashboard")
        return {"items": [], "totals": {"target": ZERO, "saved": ZERO, "monthly_needed": ZERO}}


def dashboard(user_id, first, nxt):
    """Dashboard for any period first <= date < nxt (a month, a quarter, a custom range...)."""
    last = nxt - timedelta(days=1)
    pfirst, pnxt = previous_span(first, nxt)
    budget = budget_service.month_view(user_id, last.year, last.month)  # budgets are monthly: show the last month
    months_in_range = (last.year - first.year) * 12 + last.month - first.month + 1
    today = date.today()
    ref = outlook_service.reference_day(last, today)  # 'as of' day for cards, debts and the outlook
    as_of = min(last, today)  # balances and net worth at the end of the period (never in the future)
    as_of_arg = None if as_of >= today else as_of
    trend_months = months_in_range if months_in_range >= 2 else 6
    return {
        "start": first,
        "end": last,
        "budget_month": f"{last.year}-{last.month:02d}",
        "summary": summary(user_id, first, nxt),
        "previous": summary(user_id, pfirst, pnxt),
        "by_category": by_category(user_id, first, nxt),
        "by_group": by_group(user_id, first, nxt),
        "trend": monthly_trend(user_id, min(trend_months, 24), last),
        "net_worth": net_worth(user_id, as_of_arg),
        "net_worth_trend": net_worth_trend(user_id, 12, last),
        "budget": {
            "salary": budget["salary"],
            "totals": budget["totals"],
            "alerts": [r for r in budget["rows"] if r["status"] in ("warn", "over")],
            "rows": sorted(  # every budget you set, the most used first
                (r for r in budget["rows"] if r["amount"] is not None),
                key=lambda r: (-(r["used_percent"] if r["used_percent"] is not None else -1), r["name"]),
            ),
        },
        "upcoming": recurring_service.upcoming(user_id, 30, today=ref),
        "outlook": outlook_service.outlook(user_id, last),
        "cards": card_service.overview(user_id, ref)["items"],
        "loans": loan_service.overview(user_id, ref)["items"],
        "goals": _goals_or_empty(user_id, ref),
    }
