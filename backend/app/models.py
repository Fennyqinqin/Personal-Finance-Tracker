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
    type = db.Column(db.String(20), nullable=False)  # cash / bank / savings / ewallet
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
    kind = db.Column(db.String(10), nullable=False)  # income / expense
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"))
    account_id = db.Column(db.Integer, db.ForeignKey("accounts.id"), nullable=False)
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
