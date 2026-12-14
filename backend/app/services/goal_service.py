"""Savings goals: progress, time left, how much to save per month, and whether you are on track."""
from datetime import date

from ..models import Account, Asset, Goal, db
from ..utils import CENT, ZERO, ApiError, D, money, parse_date
from . import asset_service, fx_service
from .balance_service import account_balances


def _check_links(user_id, data):
    account_id = data.get("account_id") or None
    asset_id = data.get("asset_id") or None
    if account_id and not Account.query.filter_by(id=account_id, user_id=user_id).first():
        raise ApiError("Account not found", 404)
    if asset_id and not Asset.query.filter_by(id=asset_id, user_id=user_id).first():
        raise ApiError("Asset not found", 404)
    return account_id, asset_id


def overview(user_id, today=None, include_hidden=False):
    today = today or date.today()
    q = Goal.query.filter_by(user_id=user_id)
    if not include_hidden:
        q = q.filter_by(is_active=True)
    # sorted here, not in SQL: SQL Server cannot ORDER BY an 'IS NULL' test
    goals = sorted(q.all(), key=lambda g: (not g.is_active, g.target_date is None, g.target_date or date.max, g.name.lower()))

    accounts = {a.id: a for a in Account.query.filter_by(user_id=user_id).all()}
    balances = account_balances(user_id)
    currencies = fx_service.currency_map(user_id)
    assets = {p["id"]: p for p in asset_service.positions(user_id)}

    items = []
    for g in goals:
        acc_value = asset_value = ZERO
        if g.account_id in accounts:
            acc_value = fx_service.total_in_base(user_id, {g.account_id: balances.get(g.account_id, ZERO)}, None, currencies)
        if g.asset_id in assets:
            asset_value = D(assets[g.asset_id]["market_value_base"])
        manual = D(g.saved_manual)
        saved = max(ZERO, manual + acc_value + asset_value)
        target = D(g.target_amount)
        remaining = max(ZERO, target - saved)
        percent = float(saved / target * 100) if target > 0 else 0.0

        months_left = monthly_needed = days_left = None
        status = "done" if saved >= target else "open"
        if g.target_date:
            days_left = (g.target_date - today).days
            if status != "done":
                if days_left < 0:
                    status = "overdue"
                else:
                    months_left = max(1, round(days_left / 30.4))
                    monthly_needed = (remaining / months_left).quantize(CENT)
                    total_days = max(1, (g.target_date - g.start_date).days)
                    elapsed = min(total_days, max(0, (today - g.start_date).days))
                    expected = target * elapsed / total_days  # a straight line from the start day to the target day
                    status = "on_track" if saved >= expected * D("0.95") else "behind"
        items.append({
            "id": g.id, "name": g.name, "target_amount": target, "target_date": g.target_date, "start_date": g.start_date,
            "account_id": g.account_id, "account_name": accounts[g.account_id].name if g.account_id in accounts else None,
            "asset_id": g.asset_id, "asset_name": assets[g.asset_id]["name"] if g.asset_id in assets else None,
            "saved_manual": manual, "from_account": acc_value, "from_asset": asset_value, "saved": saved,
            "remaining": remaining, "percent": percent, "days_left": days_left, "months_left": months_left,
            "monthly_needed": monthly_needed, "status": status, "note": g.note, "is_active": g.is_active,
        })
    active = [i for i in items if i["is_active"]]
    return {
        "items": items,
        "totals": {"target": sum((i["target_amount"] for i in active), ZERO), "saved": sum((i["saved"] for i in active), ZERO),
                   "monthly_needed": sum((i["monthly_needed"] or ZERO for i in active), ZERO)},
    }


def create(user_id, data):
    name = (data.get("name") or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    account_id, asset_id = _check_links(user_id, data)
    g = Goal(
        user_id=user_id, name=name, target_amount=money(data.get("target_amount"), "target amount"),
        target_date=parse_date(data["target_date"], "target date") if data.get("target_date") else None,
        account_id=account_id, asset_id=asset_id,
        saved_manual=money(data.get("saved_manual") or 0, "saved so far", allow_zero=True),
        note=(data.get("note") or "").strip()[:255] or None,
        start_date=parse_date(data.get("start_date") or date.today(), "start date"),
    )
    db.session.add(g)
    db.session.commit()
    return g


def _get(user_id, goal_id):
    g = Goal.query.filter_by(id=goal_id, user_id=user_id).first()
    if g is None:
        raise ApiError("Goal not found", 404)
    return g


def update(user_id, goal_id, data):
    g = _get(user_id, goal_id)
    if "name" in data:
        name = (data["name"] or "").strip()[:100]
        if not name:
            raise ApiError("name is required")
        g.name = name
    if "target_amount" in data:
        g.target_amount = money(data["target_amount"], "target amount")
    if "target_date" in data:
        g.target_date = parse_date(data["target_date"], "target date") if data["target_date"] else None
    if "account_id" in data or "asset_id" in data:
        g.account_id, g.asset_id = _check_links(user_id, data)
    if "saved_manual" in data:
        g.saved_manual = money(data["saved_manual"] or 0, "saved so far", allow_zero=True)
    if "note" in data:
        g.note = (data["note"] or "").strip()[:255] or None
    db.session.commit()
    return g


def add_saving(user_id, goal_id, data):
    """Put money towards the goal by hand (positive) or take some out (negative)."""
    g = _get(user_id, goal_id)
    amount = D(data.get("amount"))
    if amount == 0:
        raise ApiError("amount cannot be 0")
    new = D(g.saved_manual) + amount.quantize(CENT)
    if new < 0:
        raise ApiError("You cannot take out more than the amount saved by hand")
    g.saved_manual = new
    db.session.commit()
    return g


def set_active(user_id, goal_id, active):
    g = _get(user_id, goal_id)
    g.is_active = active
    db.session.commit()
