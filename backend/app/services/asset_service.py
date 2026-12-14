"""Database side of the assets: load trades/prices and turn them into positions."""
from collections import defaultdict
from decimal import Decimal

from ..models import Asset, AssetTransaction, AssetType, AssetValuation
from ..utils import ZERO, ApiError
from . import fx_service
from .asset_math import Trade, valued_position


def load_asset_data(user_id):
    """Everything needed to value the user's assets, loaded once."""
    assets = Asset.query.filter_by(user_id=user_id).order_by(Asset.name).all()
    ids = [a.id for a in assets]
    trades, valuations = defaultdict(list), defaultdict(list)
    if ids:
        for t in AssetTransaction.query.filter(AssetTransaction.asset_id.in_(ids)).all():
            trades[t.asset_id].append(Trade(t.id, t.type, t.trx_date, t.quantity, t.price_per_unit, t.fee))
        for v in AssetValuation.query.filter(AssetValuation.asset_id.in_(ids)).all():
            valuations[v.asset_id].append((v.val_date, v.price_per_unit))
    types = {t.id: t.name for t in AssetType.query.all()}
    return assets, trades, valuations, types


def positions(user_id, as_of=None, data=None):
    """One dict per asset: identity + quantity, cost, price, market value, P/L."""
    assets, trades, valuations, types = data or load_asset_data(user_id)
    rows = []
    rates = {}
    for a in assets:
        pos = valued_position(trades[a.id], valuations[a.id], as_of)
        cur = (a.currency_code or "IDR").upper()
        if cur not in rates:
            try:
                rates[cur] = fx_service.rate_on(user_id, cur, as_of)
            except ApiError:
                rates[cur] = Decimal(1)  # no rate yet: shown 1:1 until you add one on the Currencies page
        rate = rates[cur]
        in_base = {
            f"{k}_base": (pos[k] * rate) if pos.get(k) is not None else ZERO
            for k in ("market_value", "cost_basis", "unrealized_pl", "realized_pl", "dividends", "invested", "capital_gain", "total_return")
        }
        rows.append({
            "currency": cur,
            "rate_to_base": rate,
            **in_base,
            "id": a.id,
            "name": a.name,
            "symbol": a.symbol,
            "unit": a.unit,
            "note": a.note,
            "asset_type_id": a.asset_type_id,
            "asset_type": types.get(a.asset_type_id, "Other"),
            "is_active": a.is_active,
            **pos,
        })
    return rows


def totals(rows):
    """Totals in the base currency (foreign assets are converted with the latest rate)."""
    held = [r for r in rows if r["quantity"] > 0]
    deposit = sum((r["invested_base"] for r in rows), ZERO)
    total_return = sum((r["total_return_base"] for r in rows), ZERO)
    return {
        "deposit": deposit,
        "capital_gain": sum((r["capital_gain_base"] for r in rows), ZERO),
        "total_return": total_return,
        "return_pct": (total_return / deposit * 100) if deposit > 0 else None,
        "market_value": sum((r["market_value_base"] for r in held), ZERO),
        "cost_basis": sum((r["cost_basis_base"] for r in held), ZERO),
        "unrealized_pl": sum((r["unrealized_pl_base"] for r in held), ZERO),
        "realized_pl": sum((r["realized_pl_base"] for r in rows), ZERO),
        "dividends": sum((r["dividends_base"] for r in rows), ZERO),
    }
