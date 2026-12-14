from datetime import timedelta
from decimal import Decimal

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from ..helpers import get_owned, json_body, uid
from ..models import Account, CardInstallment, Category, Transaction, db
from ..services import card_service, fx_service, loan_service
from ..utils import ApiError, D, ZERO, money, parse_date

bp = Blueprint("transactions", __name__)
EDITABLE_TYPES = ("income", "expense", "transfer")


def _maps():
    cats = {c.id: c for c in Category.query.filter_by(user_id=uid()).all()}
    accs = {a.id: a.name for a in Account.query.filter_by(user_id=uid()).all()}
    return cats, accs


def _currencies():
    return fx_service.currency_map(uid())


def _locked_ids():
    """Ids of transactions that belong to a credit card installment plan (purchase and its fee)."""
    ids = set()
    rows = db.session.query(CardInstallment.transaction_id, CardInstallment.fee_transaction_id).filter(
        CardInstallment.user_id == uid()
    )
    for purchase_id, fee_id in rows:
        ids.add(purchase_id)
        if fee_id:
            ids.add(fee_id)
    return ids | loan_service.locked_transaction_ids(uid())


def _guard_plan(trx):
    if trx.id in _locked_ids():
        raise ApiError("This transaction belongs to a credit card installment plan or a loan payment. Remove it from the Credit cards / Debts page instead.")


def to_dict(t, cats, accs, locked=frozenset(), curs=None):
    curs = curs if curs is not None else _currencies()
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
        "currency": curs.get(t.account_id, "IDR"),
        "to_currency": curs.get(t.to_account_id) if t.to_account_id else None,
        "to_amount": t.to_amount,
        "amount_base": t.amount_base if t.amount_base is not None else t.amount,
        "rate": (t.amount_base / t.amount) if (t.amount_base is not None and t.amount) else None,
        "trx_date": t.trx_date,
        "note": t.note,
        "recurring_rule_id": t.recurring_rule_id,
        "asset_trx_id": t.asset_trx_id,
        "editable": t.type in EDITABLE_TYPES and t.asset_trx_id is None and t.id not in locked,
        "in_installment": t.id in locked,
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
        "_to_amount": data.get("to_amount"),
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
    return fx_service.fill_amounts(uid(), out, data.get("rate"))


def _csv(value):
    """'a,b,c' -> ['a','b','c'] (also accepts a single value or nothing)."""
    return [p.strip() for p in (value or "").split(",") if p.strip()]


@bp.get("/")
def list_transactions():
    q = Transaction.query.filter(Transaction.user_id == uid(), Transaction.is_deleted == False)  # noqa: E712
    args = request.args

    if args.get("start"):
        q = q.filter(Transaction.trx_date >= parse_date(args["start"], "start"))
    if args.get("end"):
        q = q.filter(Transaction.trx_date <= parse_date(args["end"], "end"))
    types = _csv(args.get("type"))
    if types:
        q = q.filter(Transaction.type.in_(types))
    accounts = [int(x) for x in _csv(args.get("account_id"))]
    if accounts:
        q = q.filter(Transaction.account_id.in_(accounts) | Transaction.to_account_id.in_(accounts))
    cat_ids = [int(x) for x in _csv(args.get("category_id"))]
    if cat_ids:  # a main category also matches its subcategories
        ids = set(cat_ids) | {c.id for c in Category.query.filter(Category.user_id == uid(), Category.parent_id.in_(cat_ids)).all()}
        q = q.filter(Transaction.category_id.in_(ids))
    if args.get("q"):
        q = q.filter(Transaction.note.ilike(f"%{args['q'].strip()}%"))

    totals = {t: D(v) for t, v in q.with_entities(Transaction.type, func.sum(func.coalesce(Transaction.amount_base, Transaction.amount)))
              .group_by(Transaction.type).all()}
    total = q.count()

    page = max(int(args.get("page") or 1), 1)
    page_size = min(max(int(args.get("page_size") or 25), 1), 200)
    rows = (
        q.order_by(Transaction.trx_date.desc(), Transaction.id.desc())
        .limit(page_size).offset((page - 1) * page_size).all()
    )
    cats, accs = _maps()
    locked = _locked_ids()
    curs = _currencies()
    return jsonify({
        "base_currency": fx_service.base_currency(uid()),
        "items": [to_dict(t, cats, accs, locked, curs) for t in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "sum_income": totals.get("income", ZERO),
        "sum_expense": totals.get("expense", ZERO),
    })


@bp.post("/")
def create_transaction():
    data = json_body()
    values = _normalize(data)
    touched = [values["account_id"], values["to_account_id"]]
    before = card_service.card_usage(uid(), touched)
    trx = Transaction(user_id=uid(), **values)
    db.session.add(trx)
    db.session.flush()
    card_service.enforce_limit(uid(), before, touched, bool(data.get("confirm_over_limit")))
    db.session.commit()
    cats, accs = _maps()
    return jsonify(to_dict(trx, cats, accs)), 201


@bp.put("/<int:trx_id>")
def update_transaction(trx_id):
    trx = get_owned(Transaction, trx_id, "Transaction")
    if trx.is_deleted:
        raise ApiError("Transaction not found", 404)
    _guard_plan(trx)
    if trx.asset_trx_id is not None or trx.type not in EDITABLE_TYPES:
        raise ApiError("Asset transactions are managed on the Assets page")
    data = json_body()
    values = _normalize(data)
    touched = [trx.account_id, trx.to_account_id, values["account_id"], values["to_account_id"]]
    before = card_service.card_usage(uid(), touched)
    for key, value in values.items():
        setattr(trx, key, value)
    db.session.flush()
    card_service.enforce_limit(uid(), before, touched, bool(data.get("confirm_over_limit")))
    db.session.commit()
    cats, accs = _maps()
    return jsonify(to_dict(trx, cats, accs))


@bp.delete("/<int:trx_id>")
def delete_transaction(trx_id):
    trx = get_owned(Transaction, trx_id, "Transaction")
    if trx.asset_trx_id is not None:
        raise ApiError("Delete this from the Assets page (it belongs to an asset trade)")
    _guard_plan(trx)
    trx.is_deleted = True
    trx.import_hash = None  # lets you import the same row again later
    db.session.commit()
    return "", 204
