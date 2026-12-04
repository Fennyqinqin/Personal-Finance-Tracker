"""Database side of the assets: load trades/prices and turn them into positions."""
from collections import defaultdict

from ..models import Asset, AssetTransaction, AssetType, AssetValuation
from ..utils import ZERO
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
    for a in assets:
        pos = valued_position(trades[a.id], valuations[a.id], as_of)
        rows.append({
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
    held = [r for r in rows if r["quantity"] > 0]
    return {
        "market_value": sum((r["market_value"] for r in held), ZERO),
        "cost_basis": sum((r["cost_basis"] for r in held), ZERO),
        "unrealized_pl": sum((r["unrealized_pl"] for r in held), ZERO),
        "realized_pl": sum((r["realized_pl"] for r in rows), ZERO),
        "dividends": sum((r["dividends"] for r in rows), ZERO),
    }
