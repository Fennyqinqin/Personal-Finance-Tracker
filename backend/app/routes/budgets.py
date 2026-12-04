from datetime import date

from flask import Blueprint, jsonify, request

from ..helpers import json_body, uid
from ..services import budget_service as svc
from ..utils import ApiError, money, parse_date, year_month_from

bp = Blueprint("budgets", __name__)


@bp.get("/")
def month_view():
    year, month = year_month_from(request.args)
    return jsonify(svc.month_view(uid(), year, month))


@bp.put("/salary")
def put_salary():
    data = json_body()
    amount = money(data.get("amount"), "salary", allow_zero=True)
    effective = parse_date(data.get("effective_from") or date.today(), "effective_from")
    svc.set_salary(uid(), amount, effective)
    return jsonify({"salary": amount, "effective_from": effective})


@bp.put("/templates")
def put_templates():
    """Save the suggestion percentages: {"items": [{"category_id": 1, "percent": 15}, ...]}"""
    items = json_body().get("items")
    if not isinstance(items, list):
        raise ApiError("items must be a list")
    svc.set_templates(uid(), items)
    return jsonify({"ok": True})


@bp.post("/apply")
def apply():
    """Turn suggestions into budget amounts for a month. They stay editable afterwards."""
    data = json_body()
    year, month = year_month_from(data)
    ids = data.get("category_ids")
    applied = svc.apply_suggestions(
        uid(), year, month,
        category_ids=set(int(i) for i in ids) if ids else None,
        overwrite=bool(data.get("overwrite")),
    )
    return jsonify({"applied": applied})


@bp.put("/item")
def put_item():
    """Edit one category's budget amount for a month. amount=null removes it."""
    data = json_body()
    year, month = year_month_from(data)
    try:
        category_id = int(data.get("category_id"))
    except (TypeError, ValueError):
        raise ApiError("category_id is required")
    amount = data.get("amount")
    svc.set_amount(uid(), year, month, category_id, None if amount in (None, "") else amount)
    return jsonify({"ok": True})
