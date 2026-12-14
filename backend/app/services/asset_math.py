"""Asset maths with the AVERAGE COST method. Pure Python (no database) so it is easy to test."""
from collections import namedtuple
from decimal import Decimal

from ..utils import D, ZERO

Trade = namedtuple("Trade", "id type trx_date quantity price_per_unit fee")


def _sorted(trades):
    return sorted(trades, key=lambda t: (t.trx_date, t.id or 0))


def compute_position(trades, as_of=None):
    """Quantity, cost basis, average cost, realized P/L and dividends from a list of Trade."""
    qty = cost = realized = dividends = invested = proceeds = ZERO
    for t in _sorted(trades):
        if as_of and t.trx_date > as_of:
            continue
        q, price, fee = D(t.quantity), D(t.price_per_unit), D(t.fee)
        if t.type == "buy":
            amount = q * price + fee  # the fee is part of what the asset cost you
            qty += q
            cost += amount
            invested += amount
        elif t.type == "sell":
            avg = cost / qty if qty > 0 else ZERO
            used = avg * q
            realized += q * price - fee - used
            proceeds += q * price - fee
            cost -= used
            qty -= q
            if qty <= 0:
                qty, cost = ZERO, ZERO
        elif t.type == "dividend":
            dividends += q * price
    return {
        "quantity": qty,
        "cost_basis": cost,
        "avg_cost": cost / qty if qty > 0 else None,
        "realized_pl": realized,
        "dividends": dividends,
        "invested": invested,  # total deposit: everything you paid in (buys + fees)
        "proceeds": proceeds,  # money received from sales (after fees)
    }


def latest_price(trades, valuations, as_of=None):
    """Newest known price: a saved valuation, or the price of the last buy/sell (valuation wins ties)."""
    best = None  # (date, priority, price)
    for v_date, price in sorted(valuations, key=lambda v: v[0]):
        if as_of and v_date > as_of:
            continue
        cand = (v_date, 1, D(price))
        if best is None or cand[:2] >= best[:2]:
            best = cand
    for t in _sorted(trades):
        if t.type in ("buy", "sell") and (not as_of or t.trx_date <= as_of):
            cand = (t.trx_date, 0, D(t.price_per_unit))
            if best is None or cand[:2] >= best[:2]:
                best = cand
    return best[2] if best else None


def valued_position(trades, valuations, as_of=None):
    pos = compute_position(trades, as_of)
    price = latest_price(trades, valuations, as_of)
    qty = pos["quantity"]
    value = qty * price if (price is not None and qty > 0) else ZERO
    unrealized = value - pos["cost_basis"] if qty > 0 else ZERO
    pct = unrealized / pos["cost_basis"] * Decimal(100) if pos["cost_basis"] > 0 else None
    capital_gain = pos["realized_pl"] + unrealized  # profit from price changes (sold + still held)
    total_return = capital_gain + pos["dividends"]  # plus dividends
    invested = pos["invested"]
    pos.update(
        last_price=price, market_value=value, unrealized_pl=unrealized, unrealized_pct=pct,
        capital_gain=capital_gain, total_return=total_return,
        return_pct=(total_return / invested * Decimal(100)) if invested > 0 else None,
    )
    return pos


def holdings_never_negative(trades):
    """False if the trades would at some point sell more than you hold."""
    qty = ZERO
    for t in _sorted(trades):
        if t.type == "buy":
            qty += D(t.quantity)
        elif t.type == "sell":
            qty -= D(t.quantity)
            if qty < 0:
                return False
    return True
