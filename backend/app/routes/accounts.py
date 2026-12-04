from decimal import Decimal

from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import Account, db
from ..utils import CENT, ApiError, D
from ..services.balance_service import account_balances

bp = Blueprint("accounts", __name__)
ACCOUNT_TYPES = ("cash", "bank", "savings", "ewallet")


def to_dict(a, balance):
    return {
        "id": a.id, "name": a.name, "type": a.type, "opening_balance": a.opening_balance,
        "balance": balance, "is_active": a.is_active,
    }


def _clean_fields(data, current=None):
    name = (data.get("name") if "name" in data else getattr(current, "name", None)) or ""
    name = name.strip()
    if not name:
        raise ApiError("name is required")
    atype = data.get("type", getattr(current, "type", None))
    if atype not in ACCOUNT_TYPES:
        raise ApiError("type must be one of: " + ", ".join(ACCOUNT_TYPES))
    opening = D(data.get("opening_balance", getattr(current, "opening_balance", 0))).quantize(CENT)
    for other in Account.query.filter_by(user_id=uid()).all():
        if other.name.strip().lower() == name.lower() and (current is None or other.id != current.id):
            raise ApiError(f"An account named '{name}' already exists", 409)
    return name[:100], atype, opening


@bp.get("/")
def list_accounts():
    q = Account.query.filter_by(user_id=uid())
    if request.args.get("include_inactive") != "1":
        q = q.filter_by(is_active=True)
    balances = account_balances(uid())
    items = [to_dict(a, balances.get(a.id, Decimal(0))) for a in q.order_by(Account.type, Account.name).all()]
    total = sum((i["balance"] for i in items if i["is_active"]), Decimal(0))
    return jsonify({"items": items, "total_balance": total})


@bp.post("/")
def create_account():
    name, atype, opening = _clean_fields(json_body())
    acc = Account(user_id=uid(), name=name, type=atype, opening_balance=opening)
    db.session.add(acc)
    db.session.commit()
    return jsonify(to_dict(acc, opening)), 201


@bp.put("/<int:account_id>")
def update_account(account_id):
    acc = get_owned(Account, account_id, "Account")
    data = json_body()
    acc.name, acc.type, acc.opening_balance = _clean_fields(data, acc)
    if "is_active" in data:
        acc.is_active = bool(data["is_active"])
    db.session.commit()
    return jsonify(to_dict(acc, account_balances(uid()).get(acc.id, Decimal(0))))


@bp.delete("/<int:account_id>")
def delete_account(account_id):
    """Hide the account (history stays). Its transactions are kept."""
    acc = get_owned(Account, account_id, "Account")
    acc.is_active = False
    db.session.commit()
    return "", 204
