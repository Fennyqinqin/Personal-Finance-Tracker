from decimal import Decimal

from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import Account, Transaction, db
from ..utils import CENT, ApiError, D
from ..services import fx_service
from ..services.balance_service import account_balances

bp = Blueprint("accounts", __name__)
ACCOUNT_TYPES = ("cash", "bank", "savings", "ewallet", "receivable")


def to_dict(a, balance, base_balance=None):
    return {
        "id": a.id, "name": a.name, "type": a.type, "opening_balance": a.opening_balance,
        "currency": (a.currency_code or "IDR").upper(),
        "balance": balance, "balance_base": balance if base_balance is None else base_balance,
        "is_active": a.is_active,
    }


def _clean_fields(data, current=None):
    name = (data.get("name") if "name" in data else getattr(current, "name", None)) or ""
    name = name.strip()
    if not name:
        raise ApiError("name is required")
    atype = data.get("type", getattr(current, "type", None))
    if current is not None and current.type in ("credit_card", "loan"):
        atype = current.type  # cards and loans are managed on their own pages
    elif atype not in ACCOUNT_TYPES:
        raise ApiError("type must be one of: " + ", ".join(ACCOUNT_TYPES))
    opening = D(data.get("opening_balance", getattr(current, "opening_balance", 0))).quantize(CENT)
    for other in Account.query.filter_by(user_id=uid()).all():
        if other.name.strip().lower() == name.lower() and (current is None or other.id != current.id):
            raise ApiError(f"An account named '{name}' already exists", 409)
    base = fx_service.base_currency(uid())
    if current is not None and current.type in ("credit_card", "loan"):
        currency = base
    else:
        currency = fx_service.clean_code(data.get("currency", getattr(current, "currency_code", None) or base))
        if current is not None and currency != (current.currency_code or base).upper():
            used = Transaction.query.filter(
                Transaction.is_deleted == False,  # noqa: E712
                (Transaction.account_id == current.id) | (Transaction.to_account_id == current.id),
            ).count()
            if used:
                raise ApiError("The currency cannot be changed after the account has transactions. Create a new account instead.")
    return name[:100], atype, opening, currency


@bp.get("/")
def list_accounts():
    q = Account.query.filter_by(user_id=uid())
    if request.args.get("include_inactive") != "1":
        q = q.filter_by(is_active=True)
    balances = account_balances(uid())
    currencies = fx_service.currency_map(uid())
    items = [
        to_dict(a, balances.get(a.id, Decimal(0)),
                fx_service.total_in_base(uid(), {a.id: balances.get(a.id, Decimal(0))}, currencies=currencies))
        for a in q.order_by(Account.type, Account.name).all()
    ]
    total = sum((i["balance_base"] for i in items if i["is_active"]), Decimal(0))
    return jsonify({"items": items, "total_balance": total, "base_currency": fx_service.base_currency(uid())})


@bp.post("/")
def create_account():
    name, atype, opening, currency = _clean_fields(json_body())
    acc = Account(user_id=uid(), name=name, type=atype, opening_balance=opening, currency_code=currency)
    db.session.add(acc)
    db.session.commit()
    return jsonify(to_dict(acc, opening)), 201


@bp.put("/<int:account_id>")
def update_account(account_id):
    acc = get_owned(Account, account_id, "Account")
    if acc.type in ("credit_card", "loan"):
        raise ApiError("Manage credit cards on the Credit cards page and loans on the Debts page")
    data = json_body()
    acc.name, acc.type, acc.opening_balance, acc.currency_code = _clean_fields(data, acc)
    if "is_active" in data:
        acc.is_active = bool(data["is_active"])
    db.session.commit()
    return jsonify(to_dict(acc, account_balances(uid()).get(acc.id, Decimal(0))))


@bp.post("/<int:account_id>/restore")
def restore_account(account_id):
    """Unhide an account (also a credit card or debt that was hidden)."""
    acc = get_owned(Account, account_id, "Account")
    acc.is_active = True
    db.session.commit()
    return jsonify({"id": acc.id, "is_active": True})


@bp.delete("/<int:account_id>")
def delete_account(account_id):
    """Hide the account (history stays). Its transactions are kept."""
    acc = get_owned(Account, account_id, "Account")
    if acc.type in ("credit_card", "loan"):
        raise ApiError("Manage credit cards on the Credit cards page and loans on the Debts page")
    acc.is_active = False
    db.session.commit()
    return "", 204
