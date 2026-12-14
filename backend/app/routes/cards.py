from decimal import Decimal

from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import Account, CreditCard, db
from ..services import card_service, fx_service
from ..utils import CENT, ZERO, ApiError, D, money

bp = Blueprint("cards", __name__)


def _day(value, label):
    try:
        day = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"{label} must be a number between 1 and 31")
    if not 1 <= day <= 31:
        raise ApiError(f"{label} must be between 1 and 31")
    return day


def _fields(data, card=None, acc=None):
    """Validate the body. For an update, anything missing keeps its current value."""
    name = (data.get("name", acc.name if acc else "") or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    for other in Account.query.filter_by(user_id=uid()).all():
        if other.name.strip().lower() == name.lower() and (acc is None or other.id != acc.id):
            raise ApiError(f"An account named '{name}' already exists", 409)

    limit = money(data.get("credit_limit", card.credit_limit if card else None), "credit limit")
    statement_day = _day(data.get("statement_day", card.statement_day if card else 25), "Statement day")
    due_day = _day(data.get("due_day", card.due_day if card else 10), "Due day")
    min_pct = D(data.get("min_payment_percent", card.min_payment_percent if card else 10)).quantize(Decimal("0.01"))
    if not 0 <= min_pct <= 100:
        raise ApiError("Minimum payment must be between 0 and 100 percent")

    current_debt = max(ZERO, -D(acc.opening_balance)) if acc else ZERO
    debt = D(data.get("opening_debt", current_debt)).quantize(CENT)
    if debt < 0:
        raise ApiError("The amount you already owe cannot be negative")
    return {
        "name": name, "credit_limit": limit, "statement_day": statement_day,
        "due_day": due_day, "min_payment_percent": min_pct, "debt": debt,
    }


@bp.get("/")
def list_cards():
    return jsonify(card_service.overview(uid(), include_hidden=request.args.get("include_hidden") == "1"))


@bp.post("/")
def create_card():
    f = _fields(json_body())
    acc = Account(user_id=uid(), name=f["name"], type="credit_card", opening_balance=-f["debt"],
              currency_code=fx_service.base_currency(uid()))
    db.session.add(acc)
    db.session.flush()
    card = CreditCard(
        user_id=uid(), account_id=acc.id, credit_limit=f["credit_limit"], statement_day=f["statement_day"],
        due_day=f["due_day"], min_payment_percent=f["min_payment_percent"],
    )
    db.session.add(card)
    db.session.commit()
    return jsonify({"id": card.id, "account_id": acc.id}), 201


@bp.put("/<int:card_id>")
def update_card(card_id):
    card = get_owned(CreditCard, card_id, "Credit card")
    acc = db.session.get(Account, card.account_id)
    f = _fields(json_body(), card, acc)
    acc.name = f["name"]
    acc.opening_balance = -f["debt"]
    card.credit_limit = f["credit_limit"]
    card.statement_day = f["statement_day"]
    card.due_day = f["due_day"]
    card.min_payment_percent = f["min_payment_percent"]
    db.session.commit()
    return jsonify({"id": card.id})


@bp.delete("/<int:card_id>")
def delete_card(card_id):
    """Hide a card you no longer use (history is kept). It must be paid off first."""
    card = get_owned(CreditCard, card_id, "Credit card")
    if card_service.owed_now(uid(), card.account_id) > Decimal("0.005"):
        raise ApiError("This card still has a balance to pay. Pay it off first.")
    acc = db.session.get(Account, card.account_id)
    acc.is_active = False
    db.session.commit()
    return "", 204


@bp.post("/<int:card_id>/restore")
def restore_card(card_id):
    """Unhide a card."""
    card = get_owned(CreditCard, card_id, "Credit card")
    db.session.get(Account, card.account_id).is_active = True
    db.session.commit()
    return jsonify({"id": card.id})


@bp.get("/purchases")
def purchases():
    """Card expenses that can still be split into installments."""
    try:
        card_id = int(request.args.get("card_id"))
    except (TypeError, ValueError):
        raise ApiError("card_id is required")
    return jsonify(card_service.eligible_purchases(uid(), card_id))


@bp.post("/installments/preview")
def preview_installment():
    _trx, card, _values, plan = card_service.build_plan(uid(), json_body())
    return jsonify(card_service.preview_dict(card, plan))


@bp.get("/installments")
def list_installments():
    card_id = request.args.get("card_id")
    return jsonify({"items": card_service.plans_list(uid(), int(card_id) if card_id else None)})


@bp.post("/installments")
def create_installment():
    row, preview = card_service.create_plan(uid(), json_body())
    return jsonify({"id": row.id, **preview}), 201


@bp.delete("/installments/<int:plan_id>")
def delete_installment(plan_id):
    card_service.delete_plan(uid(), plan_id)
    return "", 204
