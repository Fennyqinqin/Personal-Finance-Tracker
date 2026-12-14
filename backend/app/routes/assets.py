from datetime import date
from decimal import ROUND_HALF_UP

from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import Account, Asset, AssetTransaction, AssetType, AssetValuation, Category, Transaction, db
from ..services import asset_service, fx_service, market_service
from ..services.asset_math import Trade, compute_position, holdings_never_negative
from ..services.balance_service import account_balances
from ..utils import CENT, ZERO, ApiError, money, parse_date, quantity

bp = Blueprint("assets", __name__)


def _asset_fields(data, current=None):
    name = (data.get("name", getattr(current, "name", None)) or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    type_id = data.get("asset_type_id", getattr(current, "asset_type_id", None))
    try:
        asset_type = db.session.get(AssetType, int(type_id))
    except (TypeError, ValueError):
        asset_type = None
    if asset_type is None:
        raise ApiError("Choose a valid asset type")
    base = fx_service.base_currency(uid())
    currency = fx_service.clean_code(data.get("currency", getattr(current, "currency_code", None) or base))
    if current is not None and currency != (current.currency_code or base).upper():
        if AssetTransaction.query.filter_by(asset_id=current.id).count():
            raise ApiError("The currency of an asset cannot be changed after it has trades.")
    return {
        "name": name,
        "currency_code": currency,
        "asset_type_id": asset_type.id,
        "symbol": (data.get("symbol", getattr(current, "symbol", None)) or "").strip()[:20] or None,
        "unit": (data.get("unit", getattr(current, "unit", None)) or "unit").strip()[:20],
        "note": (data.get("note", getattr(current, "note", None)) or "").strip()[:255] or None,
    }


def _same_currency(asset, account):
    """An asset is bought, sold and pays dividends in ONE currency: use an account in that currency."""
    a_cur, acc_cur = (asset.currency_code or "IDR").upper(), (account.currency_code or "IDR").upper()
    if a_cur != acc_cur:
        raise ApiError(f"{asset.name} is in {a_cur}. Use an account in {a_cur} ('{account.name}' is in {acc_cur}). "
                       f"To fund it, first transfer money between your accounts on the Transactions page.")


def _base_value(account, amount, trx_date, rate=None):
    """Value in the base currency for a foreign account (None for a base-currency account)."""
    cur = (account.currency_code or "IDR").upper()
    if cur == fx_service.base_currency(uid()):
        return None
    return fx_service.to_base(uid(), amount, cur, trx_date, rate)


def _trades_of(asset_id):
    rows = AssetTransaction.query.filter_by(asset_id=asset_id).all()
    return [Trade(t.id, t.type, t.trx_date, t.quantity, t.price_per_unit, t.fee) for t in rows]


@bp.get("/types")
def types():
    return jsonify([{"id": t.id, "name": t.name} for t in AssetType.query.order_by(AssetType.id).all()])


@bp.get("/")
def list_assets():
    rows = asset_service.positions(uid())
    show_hidden = request.args.get("include_hidden") == "1"
    visible = [r for r in rows if show_hidden or r["is_active"] or r["quantity"] > 0]
    hidden_count = sum(1 for r in rows if not r["is_active"] and r["quantity"] <= 0)
    return jsonify({"items": visible, "totals": asset_service.totals(rows), "hidden_count": hidden_count,
                    "base_currency": fx_service.base_currency(uid())})


@bp.post("/")
def create_asset():
    asset = Asset(user_id=uid(), **_asset_fields(json_body()))
    db.session.add(asset)
    db.session.commit()
    return jsonify({"id": asset.id, "name": asset.name}), 201


@bp.put("/<int:asset_id>")
def update_asset(asset_id):
    asset = get_owned(Asset, asset_id, "Asset")
    for key, value in _asset_fields(json_body(), asset).items():
        setattr(asset, key, value)
    db.session.commit()
    return jsonify({"id": asset.id, "name": asset.name})


@bp.delete("/<int:asset_id>")
def delete_asset(asset_id):
    """Hide an asset you no longer hold. Its history stays."""
    asset = get_owned(Asset, asset_id, "Asset")
    pos = compute_position(_trades_of(asset.id))
    if pos["quantity"] > 0:
        raise ApiError("You still hold this asset. Record a sale first.")
    asset.is_active = False
    db.session.commit()
    return "", 204


@bp.post("/<int:asset_id>/restore")
def restore_asset(asset_id):
    """Unhide an asset."""
    asset = get_owned(Asset, asset_id, "Asset")
    asset.is_active = True
    db.session.commit()
    return jsonify({"id": asset.id, "is_active": True})


@bp.get("/<int:asset_id>")
def asset_detail(asset_id):
    asset = get_owned(Asset, asset_id, "Asset")
    position = next(p for p in asset_service.positions(uid()) if p["id"] == asset.id)
    accs = {a.id: a.name for a in Account.query.filter_by(user_id=uid()).all()}
    trades = AssetTransaction.query.filter_by(asset_id=asset.id).order_by(
        AssetTransaction.trx_date.desc(), AssetTransaction.id.desc()).all()
    vals = AssetValuation.query.filter_by(asset_id=asset.id).order_by(AssetValuation.val_date.desc()).all()
    return jsonify({
        "position": position,
        "trades": [{
            "id": t.id, "type": t.type, "trx_date": t.trx_date, "quantity": t.quantity,
            "price_per_unit": t.price_per_unit, "fee": t.fee, "account_name": accs.get(t.account_id),
            "note": t.note,
        } for t in trades],
        "valuations": [{"id": v.id, "val_date": v.val_date, "price_per_unit": v.price_per_unit} for v in vals],
    })


def _trade(asset_id, kind):
    asset = get_owned(Asset, asset_id, "Asset")
    data = json_body()
    account = get_owned(Account, data.get("account_id"), "Account")
    _same_currency(asset, account)
    qty = quantity(data.get("quantity"))
    price = money(data.get("price_per_unit"), "price")
    fee = money(data.get("fee") or 0, "fee", allow_zero=True)
    trx_date = parse_date(data.get("trx_date") or date.today(), "date")
    gross = (qty * price).quantize(CENT, rounding=ROUND_HALF_UP)

    if kind == "buy":
        amount = gross + fee
        balance = account_balances(uid()).get(account.id, ZERO)
        if balance < amount and account.type != "loan":  # a debt account is allowed to go negative (buy on credit)
            raise ApiError(f"Not enough balance in '{account.name}' (balance {balance:,.2f}, needed {amount:,.2f})")
    else:
        held = compute_position(_trades_of(asset.id), as_of=trx_date)["quantity"]
        if qty > held:
            raise ApiError(f"You only hold {held} {asset.unit} of {asset.name} on that date")
        amount = gross - fee
        if amount <= 0:
            raise ApiError("The fee is larger than the sale value")

    atx = AssetTransaction(
        asset_id=asset.id, type=kind, quantity=qty, price_per_unit=price, fee=fee,
        trx_date=trx_date, account_id=account.id, note=(data.get("note") or "").strip()[:255] or None,
    )
    db.session.add(atx)
    db.session.flush()  # gives atx.id
    verb = "Buy" if kind == "buy" else "Sell"
    db.session.add(Transaction(
        user_id=uid(), account_id=account.id, type="asset_buy" if kind == "buy" else "asset_sell",
        amount=amount, amount_base=_base_value(account, amount, trx_date, data.get("rate")), trx_date=trx_date, asset_trx_id=atx.id,
        note=f"{verb} {asset.name} {qty.normalize():f} {asset.unit} @ {price:,.2f}"[:255],
    ))
    db.session.commit()
    return jsonify({"id": atx.id, "amount": amount}), 201


@bp.post("/<int:asset_id>/buy")
def buy(asset_id):
    return _trade(asset_id, "buy")


@bp.post("/<int:asset_id>/sell")
def sell(asset_id):
    return _trade(asset_id, "sell")


@bp.post("/<int:asset_id>/dividend")
def dividend(asset_id):
    """Dividend / interest received: counted as income and linked to the asset."""
    asset = get_owned(Asset, asset_id, "Asset")
    data = json_body()
    account = get_owned(Account, data.get("account_id"), "Account")
    _same_currency(asset, account)
    amount = money(data.get("amount"))
    trx_date = parse_date(data.get("trx_date") or date.today(), "date")

    cat = Category.query.filter_by(user_id=uid(), kind="income", parent_id=None, name="Investment Income").first()
    if cat is None:
        cat = Category(user_id=uid(), kind="income", name="Investment Income")
        db.session.add(cat)
        db.session.flush()
    elif not cat.is_active:
        cat.is_active = True

    atx = AssetTransaction(
        asset_id=asset.id, type="dividend", quantity=1, price_per_unit=amount, fee=0,
        trx_date=trx_date, account_id=account.id, note=(data.get("note") or "").strip()[:255] or None,
    )
    db.session.add(atx)
    db.session.flush()
    db.session.add(Transaction(
        user_id=uid(), account_id=account.id, type="income", category_id=cat.id, amount=amount,
        amount_base=_base_value(account, amount, trx_date, data.get("rate")),
        trx_date=trx_date, asset_trx_id=atx.id, note=f"Dividend {asset.name}"[:255],
    ))
    db.session.commit()
    return jsonify({"id": atx.id}), 201


@bp.post("/<int:asset_id>/valuation")
def add_valuation(asset_id):
    """Save today's market price (one price per date)."""
    asset = get_owned(Asset, asset_id, "Asset")
    data = json_body()
    val_date = parse_date(data.get("val_date") or date.today(), "date")
    price = money(data.get("price_per_unit"), "price")
    row = AssetValuation.query.filter_by(asset_id=asset.id, val_date=val_date).first()
    if row is None:
        db.session.add(AssetValuation(asset_id=asset.id, val_date=val_date, price_per_unit=price))
    else:
        row.price_per_unit = price
    db.session.commit()
    return jsonify({"ok": True}), 201


@bp.post("/auto-prices")
def auto_prices():
    """Fetch today's prices for the assets that have a symbol (needs internet on the computer running the backend)."""
    return jsonify(market_service.update_prices(uid()))


@bp.delete("/valuations/<int:val_id>")
def delete_valuation(val_id):
    row = db.session.get(AssetValuation, val_id)
    if row is None:
        raise ApiError("Price not found", 404)
    get_owned(Asset, row.asset_id, "Asset")  # ownership check
    db.session.delete(row)
    db.session.commit()
    return "", 204


@bp.delete("/trades/<int:atx_id>")
def delete_trade(atx_id):
    """Remove a buy / sell / dividend together with the money movement it created."""
    atx = db.session.get(AssetTransaction, atx_id)
    if atx is None:
        raise ApiError("Trade not found", 404)
    asset = get_owned(Asset, atx.asset_id, "Asset")
    remaining = [t for t in _trades_of(asset.id) if t.id != atx.id]
    if not holdings_never_negative(remaining):
        raise ApiError("Cannot delete: later sales depend on this purchase. Delete those sales first.")
    Transaction.query.filter_by(asset_trx_id=atx.id).delete(synchronize_session=False)
    db.session.delete(atx)
    db.session.commit()
    return "", 204
