"""Account balances are always computed from transactions, never stored (cannot go out of sync)."""
from decimal import Decimal

from sqlalchemy import func

from ..models import Account, Transaction, db
from ..utils import D

# These add money to the account. Everything else (expense, asset_buy, transfer-out) removes it.
INFLOW_TYPES = ("income", "asset_sell")


def account_balances(user_id, as_of=None):
    """{account_id: Decimal balance} = opening balance + all movements (up to as_of)."""
    balances = {a.id: D(a.opening_balance) for a in Account.query.filter_by(user_id=user_id).all()}

    base = db.session.query(Transaction.account_id, Transaction.type, func.sum(Transaction.amount)).filter(
        Transaction.user_id == user_id,
        Transaction.is_deleted == False,  # noqa: E712
    )
    if as_of:
        base = base.filter(Transaction.trx_date <= as_of)
    for account_id, ttype, total in base.group_by(Transaction.account_id, Transaction.type).all():
        total = D(total)
        balances[account_id] = balances.get(account_id, Decimal(0)) + (total if ttype in INFLOW_TYPES else -total)

    incoming = db.session.query(
        Transaction.to_account_id, func.sum(func.coalesce(Transaction.to_amount, Transaction.amount))  # cross-currency: the amount that arrived
    ).filter(
        Transaction.user_id == user_id,
        Transaction.is_deleted == False,  # noqa: E712
        Transaction.type == "transfer",
        Transaction.to_account_id.isnot(None),
    )
    if as_of:
        incoming = incoming.filter(Transaction.trx_date <= as_of)
    for account_id, total in incoming.group_by(Transaction.to_account_id).all():
        balances[account_id] = balances.get(account_id, Decimal(0)) + D(total)

    return balances
