from datetime import timedelta
from decimal import Decimal

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from ..helpers import get_owned, json_body, uid
from ..models import Account, Category, Transaction, db
from ..utils import ApiError, D, ZERO, money, parse_date

bp = Blueprint("transactions", __name__)
EDITABLE_TYPES = ("income", "expense", "transfer")


def _maps():
    cats = {c.id: c for c in Category.query.filter_by(user_id=uid()).all()}
    accs = {a.id: a.name for a in Account.query.filter_by(user_id=uid()).all()}
    return cats, accs


def to_dict(t, cats, accs):
    cat = cats.get(t.category_id)
    parent = cats.get(cat.parent_id) if (cat and cat.parent_id) else None
    label = None
    if cat:
        label = f"{parent.name} › {cat.name}" if parent else cat.name
    return {
        "id": t.id,
        "type": t.type,
        "account_id": t.account_id,
        "account_name": accs.get(t.account_id),
        "to_account_id": t.to_account_id,
        "to_account_name": accs.get(t.to_account_id),
        "category_id": t.category_id,
        "category_label": label,
        "amount": t.amount,
        "trx_date": t.trx_date,
        "note": t.note,
        "recurring_rule_id": t.recurring_rule_id,
        "asset_trx_id": t.asset_trx_id,
        "editable": t.type in EDITABLE_TYPES and t.asset_trx_id is None,
    }


def _normalize(data):
    """Validate the request body and return the column values."""
    ttype = data.get("type")
    if ttype not in EDITABLE_TYPES:
        raise ApiError("type must be income, expense or transfer")
    account = get_owned(Account, data.get("account_id"), "Account")
    out = {
        "type": ttype,
        "account_id": account.id,
        "amount": money(data.get("amount")),
        "trx_date": parse_date(data.get("trx_date") or data.get("date"), "date"),
        "note": ((data.get("note") or "").strip()[:255]) or None,
        "category_id": None,
        "to_account_id": None,
    }
    if ttype == "transfer":
        to = get_owned(Account, data.get("to_account_id"), "Destination account")
        if to.id == account.id:
            raise ApiError("Source and destination account must be different")
        out["to_account_id"] = to.id
    else:
        cat = get_owned(Category, data.get("category_id"), "Category")
        if cat.kind != ttype:
            raise ApiError(f"'{cat.name}' is not an {ttype} category")
        out["category_id"] = cat.id
    return out


@bp.get("/")
def list_transactions():
    q = Transaction.query.filter(Transaction.user_id == uid(), Transaction.is_deleted == False)  # noqa: E712
    args = request.args

    if args.get("start"):
        q = q.filter(Transaction.trx_date >= parse_date(args["start"], "start"))
    if args.get("end"):
        q = q.filter(Transaction.trx_date <= parse_date(args["end"], "end"))
    if args.get("type"):
        q = q.filter(Transaction.type == args["type"])
    if args.get("account_id"):
        a = int(args["account_id"])
        q = q.filter((Transaction.account_id == a) | (Transaction.to_account_id == a))
    if args.get("category_id"):
        cid = int(args["category_id"])  # a main category also matches its subcategories
        ids = [cid] + [c.id for c in Category.query.filter_by(user_id=uid(), parent_id=cid).all()]
        q = q.filter(Transaction.category_id.in_(ids))
    if args.get("q"):
        q = q.filter(Transaction.note.ilike(f"%{args['q'].strip()}%"))

    totals = {t: D(v) for t, v in q.with_entities(Transaction.type, func.sum(Transaction.amount))
              .group_by(Transaction.type).all()}
    total = q.count()

    page = max(int(args.get("page") or 1), 1)
    page_size = min(max(int(args.get("page_size") or 25), 1), 200)
    rows = (
        q.order_by(Transaction.trx_date.desc(), Transaction.id.desc())
        .limit(page_size).offset((page - 1) * page_size).all()
    )
    cats, accs = _maps()
    return jsonify({
        "items": [to_dict(t, cats, accs) for t in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "sum_income": totals.get("income", ZERO),
        "sum_expense": totals.get("expense", ZERO),
    })


@bp.post("/")
def create_transaction():
    values = _normalize(json_body())
    trx = Transaction(user_id=uid(), **values)
    db.session.add(trx)
    db.session.commit()
    cats, accs = _maps()
    return jsonify(to_dict(trx, cats, accs)), 201


@bp.put("/<int:trx_id>")
def update_transaction(trx_id):
    trx = get_owned(Transaction, trx_id, "Transaction")
    if trx.is_deleted:
        raise ApiError("Transaction not found", 404)
    if trx.asset_trx_id is not None or trx.type not in EDITABLE_TYPES:
        raise ApiError("Asset transactions are managed on the Assets page")
    for key, value in _normalize(json_body()).items():
        setattr(trx, key, value)
    db.session.commit()
    cats, accs = _maps()
    return jsonify(to_dict(trx, cats, accs))


@bp.delete("/<int:trx_id>")
def delete_transaction(trx_id):
    trx = get_owned(Transaction, trx_id, "Transaction")
    if trx.asset_trx_id is not None:
        raise ApiError("Delete this from the Assets page (it belongs to an asset trade)")
    trx.is_deleted = True
    trx.import_hash = None  # lets you import the same row again later
    db.session.commit()
    return "", 204
