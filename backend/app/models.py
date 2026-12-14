"""Database models.

They mirror database/finance_app_mssql.sql for the tables this app uses, so you can either
let the app create the tables (db.create_all) or run the SQL script yourself.
"""
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

Money = db.Numeric(18, 2)
Qty = db.Numeric(18, 6)
# BIGINT in SQL Server, plain INTEGER in SQLite (SQLite only auto-numbers INTEGER keys)
BigId = db.BigInteger().with_variant(db.Integer, "sqlite")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    base_currency = db.Column(db.String(3), nullable=False, default="IDR")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Account(db.Model):
    __tablename__ = "accounts"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # cash / bank / savings / ewallet / receivable / credit_card / loan
    currency_code = db.Column(db.String(3), nullable=False, default="IDR")
    opening_balance = db.Column(Money, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Category(db.Model):
    """Income AND expense categories. parent_id NULL = main category, otherwise subcategory."""
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)  # income / expense
    parent_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    group_tag = db.Column(db.String(10))  # need / want / saving
    color = db.Column(db.String(10))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class RecurringRule(db.Model):
    """Fixed monthly / yearly income or expense."""
    __tablename__ = "recurring_rules"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    kind = db.Column(db.String(10), nullable=False)  # income / expense / transfer
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"))  # empty for a transfer
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False)
    to_account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"))  # transfer only: where the money goes
    amount = db.Column(Money, nullable=False)
    frequency = db.Column(db.String(10), nullable=False)  # monthly / yearly
    day_of_month = db.Column(db.SmallInteger, nullable=False, default=1)
    month_of_year = db.Column(db.SmallInteger)  # yearly only
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    next_due_date = db.Column(db.Date, nullable=False)
    auto_post = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AssetType(db.Model):
    __tablename__ = "asset_types"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)


class Asset(db.Model):
    __tablename__ = "assets"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    asset_type_id = db.Column(db.Integer, db.ForeignKey("asset_types.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    symbol = db.Column(db.String(20))
    unit = db.Column(db.String(20), nullable=False, default="unit")
    currency_code = db.Column(db.String(3), nullable=False, default="IDR")
    note = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class AssetTransaction(db.Model):
    """buy / sell / dividend of an asset. The money side lives in `transactions`."""
    __tablename__ = "asset_transactions"
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False)
    type = db.Column(db.String(10), nullable=False)  # buy / sell / dividend
    quantity = db.Column(Qty, nullable=False, default=0)
    price_per_unit = db.Column(Money, nullable=False)
    fee = db.Column(Money, nullable=False, default=0)
    trx_date = db.Column(db.Date, nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False)
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class AssetValuation(db.Model):
    """Market price snapshot, used for profit/loss and net worth."""
    __tablename__ = "asset_valuations"
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False)
    val_date = db.Column(db.Date, nullable=False)
    price_per_unit = db.Column(Money, nullable=False)


class Transaction(db.Model):
    """type: income / expense / transfer / asset_buy / asset_sell.

    asset_buy and asset_sell move money out of / into an account but are NOT counted as
    expense or income in the reports (your net worth does not change when you buy gold).
    """
    __tablename__ = "transactions"
    id = db.Column(BigId, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False)
    to_account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"))  # transfer only
    type = db.Column(db.String(12), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"))
    amount = db.Column(Money, nullable=False)
    trx_date = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(255))
    recurring_rule_id = db.Column(db.Integer, db.ForeignKey("recurring_rules.id"))
    asset_trx_id = db.Column(db.Integer, db.ForeignKey("asset_transactions.id"))
    to_amount = db.Column(Money)  # transfer between currencies: amount that ARRIVES (in the destination currency)
    amount_base = db.Column(Money)  # income/expense value in the base currency at the rate of that day (NULL = same as amount)
    import_hash = db.Column(db.String(64))  # duplicate protection for Excel import
    is_deleted = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.Index("IX_trx_user_date", "user_id", "trx_date"),
        db.Index("IX_trx_category", "category_id", "trx_date"),
        db.Index("IX_trx_account", "account_id"),
    )


class SalarySetting(db.Model):
    __tablename__ = "salary_settings"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    amount = db.Column(Money, nullable=False)
    effective_from = db.Column(db.Date, nullable=False)


class BudgetTemplate(db.Model):
    """The SUGGESTION: percent of salary for a main expense category."""
    __tablename__ = "budget_templates"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    percent = db.Column(db.Numeric(5, 2), nullable=False)


class Budget(db.Model):
    """The budget you actually use for a month. amount NULL = suggestion not applied yet."""
    __tablename__ = "budgets"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    year = db.Column(db.SmallInteger, nullable=False)
    month = db.Column(db.SmallInteger, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    suggested_amount = db.Column(Money, nullable=False, default=0)
    amount = db.Column(Money)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class CreditCard(db.Model):
    """Settings of a credit card. The card itself is an Account of type 'credit_card'
    whose balance is NEGATIVE while you owe the bank."""
    __tablename__ = "credit_cards"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False, unique=True)
    credit_limit = db.Column(Money, nullable=False)
    statement_day = db.Column(db.SmallInteger, nullable=False, default=25)  # bank closes the statement
    due_day = db.Column(db.SmallInteger, nullable=False, default=10)  # you must have paid by this day
    min_payment_percent = db.Column(db.Numeric(5, 2), nullable=False, default=10)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class CardInstallment(db.Model):
    """A card purchase split into monthly installments (split bill)."""
    __tablename__ = "card_installments"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    card_id = db.Column(db.Integer, db.ForeignKey("credit_cards.id"), nullable=False)
    transaction_id = db.Column(BigId, db.ForeignKey("transactions.id"), nullable=False)  # the purchase
    fee_transaction_id = db.Column(BigId, db.ForeignKey("transactions.id"))  # interest/fees expense
    description = db.Column(db.String(255))
    principal = db.Column(Money, nullable=False)  # amount that was split
    interest_percent = db.Column(db.Numeric(6, 3), nullable=False, default=0)  # flat, per month
    admin_fee = db.Column(Money, nullable=False, default=0)
    fee_total = db.Column(Money, nullable=False, default=0)  # all interest + fees of the plan
    months = db.Column(db.SmallInteger, nullable=False)
    start_date = db.Column(db.Date, nullable=False)  # day it was converted
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Loan(db.Model):
    """A debt you pay back (bank loan, motorbike credit, money borrowed from family...).
    The loan itself is an Account of type 'loan' whose balance is NEGATIVE while you still owe."""
    __tablename__ = "loans"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False, unique=True)
    lender = db.Column(db.String(100))
    original_amount = db.Column(Money, nullable=False)  # what you borrowed in total
    interest_percent = db.Column(db.Numeric(6, 3), nullable=False, default=0)  # per year, information only
    monthly_payment = db.Column(Money, nullable=False, default=0)  # the installment you agreed on
    due_day = db.Column(db.SmallInteger, nullable=False, default=1)
    start_date = db.Column(db.Date, nullable=False)
    term_months = db.Column(db.SmallInteger)
    note = db.Column(db.String(255))
    debt_type = db.Column(db.String(10), nullable=False, default="cash")  # cash = money in an account / asset = bought an asset on credit
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"))  # asset debts: the asset that was bought
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class LoanPayment(db.Model):
    """One repayment, split into principal (lowers the debt) and interest (an expense)."""
    __tablename__ = "loan_payments"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    loan_id = db.Column(db.Integer, db.ForeignKey("loans.id"), nullable=False)
    pay_date = db.Column(db.Date, nullable=False)
    principal = db.Column(Money, nullable=False, default=0)
    interest = db.Column(Money, nullable=False, default=0)
    principal_trx_id = db.Column(BigId, db.ForeignKey("transactions.id"))
    interest_trx_id = db.Column(BigId, db.ForeignKey("transactions.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class ExchangeRate(db.Model):
    """How many units of the base currency one unit of `currency_code` is worth on `rate_date`."""
    __tablename__ = "exchange_rates"
    id = db.Column(db.Integer, primary_key=True)
    currency_code = db.Column(db.String(3), nullable=False)
    rate_date = db.Column(db.Date, nullable=False)
    rate_to_base = db.Column(db.Numeric(18, 6), nullable=False)

    __table_args__ = (db.UniqueConstraint("currency_code", "rate_date", name="UQ_fx"),)


class Goal(db.Model):
    """A savings goal. Saved so far = manual amount + balance of the linked account + value of the linked asset."""
    __tablename__ = "goals"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    target_amount = db.Column(Money, nullable=False)
    target_date = db.Column(db.Date)
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"))
    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"))
    saved_manual = db.Column(Money, nullable=False, default=0)
    note = db.Column(db.String(255))
    start_date = db.Column(db.Date, nullable=False)  # the day the goal began (for the "on track" check)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
