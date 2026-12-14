"""Automatic exchange rates and asset prices from free public sources (no account or key needed).

Exchange rates : open.er-api.com, then api.frankfurter.dev as a back-up.
Crypto prices  : CoinGecko (asset symbol = coin id like 'bitcoin', or a ticker like 'BTC').
Other prices   : Yahoo Finance (asset symbol = ticker, e.g. AAPL; Indonesian stocks: BBCA, the app adds '.JK').
Gold, property, vehicles, deposits and most Indonesian mutual funds have no free source: type those by hand.

Every function returns what worked and what failed, with the reason, and never stops at the first error.
The computer running the backend needs internet access to these sites."""
import json
import urllib.parse
import urllib.request
from datetime import date
from decimal import Decimal

from ..models import Asset, AssetType, AssetValuation, db
from ..utils import ApiError, D
from . import fx_service

TIMEOUT = 12
UA = {"User-Agent": "Mozilla/5.0 (Personal-Finance-Tracker)", "Accept": "application/json"}


def _get_json(url):
    """One HTTP GET returning parsed JSON (the one place that touches the network, easy to replace in tests)."""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 (fixed https URLs only)
        return json.loads(resp.read().decode("utf-8"))


def _q(value):
    return urllib.parse.quote(str(value), safe="")


# ------------------------------------------------------------------ exchange rates
def fetch_rate(code, base):
    """How many `base` one unit of `code` is worth (e.g. 1 USD = 16,000 IDR). Tries two sources."""
    errors = []
    try:
        data = _get_json(f"https://open.er-api.com/v6/latest/{_q(code)}")
        rate = (data.get("rates") or {}).get(base)
        if data.get("result") == "success" and rate:
            return D(rate), "open.er-api.com"
        errors.append("open.er-api.com has no rate for it")
    except Exception as exc:  # network down, blocked, bad JSON...
        errors.append(f"open.er-api.com: {exc.__class__.__name__}")
    try:
        data = _get_json(f"https://api.frankfurter.dev/v1/latest?base={_q(code)}&symbols={_q(base)}")
        rate = (data.get("rates") or {}).get(base)
        if rate:
            return D(rate), "frankfurter.dev"
        errors.append("frankfurter.dev has no rate for it")
    except Exception as exc:
        errors.append(f"frankfurter.dev: {exc.__class__.__name__}")
    raise ApiError("; ".join(errors))


def update_rates(user_id, today=None):
    today = today or date.today()
    base = fx_service.base_currency(user_id)
    codes = {c for c in fx_service.currency_map(user_id).values()}
    codes |= {(a.currency_code or "").upper() for a in Asset.query.filter_by(user_id=user_id, is_active=True).all()}
    codes |= {r["currency_code"] for r in fx_service.list_rates(user_id)["latest"]}
    codes = sorted(c for c in codes if c and c != base)
    updated, failed = [], []
    for code in codes:
        try:
            rate, source = fetch_rate(code, base)
            fx_service.set_rate(user_id, code, rate, today)
            updated.append({"currency": code, "rate": rate, "source": source})
        except ApiError as exc:
            failed.append({"currency": code, "reason": exc.message})
    return {"base": base, "date": today, "updated": updated, "failed": failed, "checked": len(codes)}


# ------------------------------------------------------------------ asset prices
def _yahoo_price(symbol):
    try:
        data = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{_q(symbol)}?range=5d&interval=1d")
    except Exception as exc:  # Yahoo answers 404 for an unknown symbol; also covers no internet
        raise ApiError(f"{symbol}: not found or not reachable ({exc.__class__.__name__})")
    result = ((data.get("chart") or {}).get("result") or [None])[0]
    if not result:
        raise ApiError("symbol not found")
    meta = result.get("meta") or {}
    price = meta.get("regularMarketPrice")
    if not price:
        raise ApiError("no price in the answer")
    return D(price), (meta.get("currency") or "").upper()


def price_from_yahoo(asset, base):
    symbol = (asset.symbol or "").strip()
    candidates = [symbol]
    if base == "IDR" and "." not in symbol and "=" not in symbol and "-" not in symbol:
        candidates.insert(0, f"{symbol}.JK")  # Indonesian stock: BBCA -> BBCA.JK
    last = None
    for sym in candidates:
        try:
            price, cur = _yahoo_price(sym)
        except ApiError as exc:
            last = exc
            continue
        if cur and cur != (asset.currency_code or "").upper():
            if len(candidates) > 1 and sym != candidates[-1]:
                last = ApiError(f"{sym} is priced in {cur}")
                continue
            raise ApiError(f"the price is in {cur} but the asset is in {asset.currency_code}; change the asset's currency or enter the price by hand")
        return price, "Yahoo Finance"
    raise last or ApiError("symbol not found")


def price_from_coingecko(asset):
    cur = (asset.currency_code or "IDR").lower()
    coin = (asset.symbol or "").strip().lower()

    def lookup(coin_id):
        data = _get_json(f"https://api.coingecko.com/api/v3/simple/price?ids={_q(coin_id)}&vs_currencies={_q(cur)}")
        return (data.get(coin_id) or {}).get(cur)

    price = lookup(coin)
    if not price:  # maybe a ticker like BTC: ask CoinGecko which coin that is
        found = _get_json(f"https://api.coingecko.com/api/v3/search?query={_q(coin)}")
        match = next((c for c in found.get("coins", []) if (c.get("symbol") or "").lower() == coin), None)
        if match:
            price = lookup(match["id"])
    if not price:
        raise ApiError(f"CoinGecko has no {cur.upper()} price for '{asset.symbol}'")
    return D(price), "CoinGecko"


def save_price(asset, price, on_date):
    row = AssetValuation.query.filter_by(asset_id=asset.id, val_date=on_date).first()
    if row is None:
        db.session.add(AssetValuation(asset_id=asset.id, val_date=on_date, price_per_unit=price))
    else:
        row.price_per_unit = price
    db.session.commit()


def update_prices(user_id, today=None):
    today = today or date.today()
    base = fx_service.base_currency(user_id)
    types = {t.id: t.name for t in AssetType.query.all()}
    updated, failed, skipped = [], [], []
    for a in Asset.query.filter_by(user_id=user_id, is_active=True).order_by(Asset.name).all():
        if not (a.symbol or "").strip():
            skipped.append({"asset": a.name, "reason": "no symbol"})
            continue
        try:
            if types.get(a.asset_type_id) == "Crypto":
                price, source = price_from_coingecko(a)
            else:
                price, source = price_from_yahoo(a, base)
            price = price.quantize(Decimal("0.01"))
            if price <= 0:
                raise ApiError("the price is too small to store with 2 decimals; enter it by hand")
            save_price(a, price, today)
            updated.append({"asset": a.name, "price": price, "currency": a.currency_code, "source": source})
        except ApiError as exc:
            failed.append({"asset": a.name, "reason": exc.message})
        except Exception as exc:  # network down, blocked, unexpected answer
            failed.append({"asset": a.name, "reason": f"could not reach the price source ({exc.__class__.__name__})"})
    return {"date": today, "updated": updated, "failed": failed, "skipped": skipped}
