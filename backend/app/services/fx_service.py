"""Foreign currency.

- Every account has ONE currency (its transactions are in that currency).
- The base currency (default IDR) is what totals, budgets and charts are shown in.
- Exchange rates are typed in by you (Currencies page): "1 USD = 16,000 IDR on 2026-12-01".
- An income/expense keeps `amount_base` = amount x rate of ITS day, so old months do not change when rates move.
- Account balances are shown in their own currency; net worth converts them with the latest rate.
- A transfer between two currencies stores both sides: `amount` leaves, `to_amount` arrives.
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from ..models import Account, ExchangeRate, User, db
from ..utils import CENT, ZERO, ApiError, D

RATE_Q = Decimal("0.000001")


def base_currency(user_id=None):
    user = db.session.get(User, user_id) if user_id else User.query.order_by(User.id).first()
    return (user.base_currency if user and user.base_currency else "IDR").strip().upper()


def clean_code(value):
    code = (value or "").strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise ApiError("A currency code has 3 letters, e.g. USD, SGD, MYR")
    return code


def rate_on(user_id, currency, on_date=None):
    """Base units per 1 unit of `currency` on that day (latest rate on/before the day, else the nearest later one)."""
    currency = (currency or "").upper()
    if currency == base_currency(user_id):
        return Decimal(1)
    on_date = on_date or date.today()
    row = (ExchangeRate.query.filter(ExchangeRate.currency_code == currency, ExchangeRate.rate_date <= on_date)
           .order_by(ExchangeRate.rate_date.desc()).first())
    if row is None:
        row = ExchangeRate.query.filter(ExchangeRate.currency_code == currency).order_by(ExchangeRate.rate_date).first()
    if row is None:
        raise ApiError(f"No exchange rate for {currency} yet. Add one on the Currencies page.", 400, code="no_rate")
    return D(row.rate_to_base)


def to_base(user_id, amount, currency, on_date=None, rate=None):
    r = D(rate) if rate not in (None, "") else rate_on(user_id, currency, on_date)
    return (D(amount) * r).quantize(CENT, rounding=ROUND_HALF_UP)


def convert(user_id, amount, from_cur, to_cur, on_date=None):
    """amount in from_cur -> to_cur through the base currency."""
    if from_cur == to_cur:
        return D(amount)
    base = D(amount) * rate_on(user_id, from_cur, on_date)
    return (base / rate_on(user_id, to_cur, on_date)).quantize(CENT, rounding=ROUND_HALF_UP)


def currency_map(user_id):
    return {a.id: (a.currency_code or "IDR").upper() for a in Account.query.filter_by(user_id=user_id).all()}


def total_in_base(user_id, balances, on_date=None, currencies=None, only_ids=None):
    """Sum {account_id: native balance} in the base currency (latest rate)."""
    currencies = currencies or currency_map(user_id)
    cache, total = {}, ZERO
    for acc_id, bal in balances.items():
        if only_ids is not None and acc_id not in only_ids:
            continue
        cur = currencies.get(acc_id, "IDR")
        if cur not in cache:
            try:
                cache[cur] = rate_on(user_id, cur, on_date)
            except ApiError:
                cache[cur] = Decimal(1)  # no rate yet: count it 1:1 rather than break the page
        total += D(bal) * cache[cur]
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def require_base_account(user_id, account, label="Account"):
    """Cards, loans and assets work in the base currency only."""
    if (account.currency_code or "IDR").upper() != base_currency(user_id):
        raise ApiError(f"{label} must be in {base_currency(user_id)}. Cards, debts and assets use the base currency.")


def fill_amounts(user_id, values, rate=None):
    """Set amount_base / to_amount in the validated transaction `values` dict (before it is saved).
    Raises ApiError(code='no_rate') when a needed rate is missing."""
    src = db.session.get(Account, values["account_id"])
    scur = (src.currency_code or "IDR").upper()
    base = base_currency(user_id)
    values["to_amount"] = None
    values["amount_base"] = None
    if values["type"] in ("income", "expense"):
        if scur != base:
            values["amount_base"] = to_base(user_id, values["amount"], scur, values["trx_date"], rate)
    elif values["type"] == "transfer":
        dst = db.session.get(Account, values["to_account_id"])
        dcur = (dst.currency_code or "IDR").upper()
        if dcur != scur:
            given = values.pop("_to_amount", None)
            values["to_amount"] = (
                D(given).quantize(CENT, rounding=ROUND_HALF_UP) if given not in (None, "")
                else convert(user_id, values["amount"], scur, dcur, values["trx_date"])
            )
            if values["to_amount"] <= 0:
                raise ApiError("The amount received must be greater than 0")
    values.pop("_to_amount", None)
    return values


# ------------------------------------------------------------ rates CRUD
def list_rates(user_id):
    base = base_currency(user_id)
    used = {c for c in currency_map(user_id).values() if c != base}
    rows = ExchangeRate.query.order_by(ExchangeRate.currency_code, ExchangeRate.rate_date.desc()).all()
    latest = {}
    for r in rows:
        latest.setdefault(r.currency_code, r)
    return {
        "base": base,
        "currencies": sorted(set(latest) | used),
        "missing": sorted(c for c in used if c not in latest),
        "latest": [{"currency_code": c, "rate": D(r.rate_to_base), "rate_date": r.rate_date} for c, r in sorted(latest.items())],
        "history": [{"id": r.id, "currency_code": r.currency_code, "rate": D(r.rate_to_base), "rate_date": r.rate_date} for r in rows],
    }


def set_rate(user_id, code, rate, rate_date):
    code = clean_code(code)
    if code == base_currency(user_id):
        raise ApiError(f"{code} is your base currency; its rate is always 1")
    rate = D(rate).quantize(RATE_Q, rounding=ROUND_HALF_UP)
    if rate <= 0:
        raise ApiError("The rate must be greater than 0")
    row = ExchangeRate.query.filter_by(currency_code=code, rate_date=rate_date).first()
    if row is None:
        row = ExchangeRate(currency_code=code, rate_date=rate_date, rate_to_base=rate)
        db.session.add(row)
    else:
        row.rate_to_base = rate
    db.session.commit()
    return row


def delete_rate(rate_id):
    row = db.session.get(ExchangeRate, rate_id)
    if row is None:
        raise ApiError("Rate not found", 404)
    db.session.delete(row)
    db.session.commit()
