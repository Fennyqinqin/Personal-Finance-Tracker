"""First-start data: the single user, asset types and (optionally) starter categories."""
from decimal import Decimal

from werkzeug.security import generate_password_hash

from .models import Account, BudgetTemplate, Category, AssetType, User, db

DEFAULT_PASSWORD = "change-me"  # only until you change it on the Account page
ASSET_TYPES = ["Gold", "Stock", "Mutual Fund", "Bond", "Crypto", "Deposit", "Property", "Vehicle", "Other"]

COLORS = ["#6366f1", "#f97316", "#0ea5e9", "#ef4444", "#a855f7", "#14b8a6", "#eab308", "#ec4899", "#22c55e", "#64748b"]

# name, group (need/want), suggested % of salary, subcategories. All of it is editable in the app.
STARTER_EXPENSES = [
    ("Housing", "need", 25, ["Rent / Mortgage", "Electricity & Water", "Internet & Phone", "Home Maintenance"]),
    ("Food", "need", 15, ["Groceries", "Eating Out"]),
    ("Transport", "need", 8, ["Fuel", "Parking & Toll", "Online Transport", "Vehicle Service"]),
    ("Health", "need", 3, ["Doctor & Medicine", "Insurance"]),
    ("Education", "need", 5, ["School Fees", "Courses & Books"]),
    ("Family", "need", 4, ["Household Help", "Kids", "Parents Support"]),
    ("Entertainment", "want", 5, ["Subscriptions", "Hobbies", "Travel & Holiday"]),
    ("Shopping", "want", 5, ["Clothing", "Electronics", "Gifts"]),
    ("Charity", "need", 3, ["Zakat", "Donation"]),
]
STARTER_INCOME = ["Salary", "Bonus", "Investment Income", "Other Income"]
STARTER_ACCOUNTS = [("Cash", "cash"), ("Main Bank", "bank"), ("Savings", "savings")]


def run(app):
    """Idempotent: safe to call on every start."""
    user = User.query.order_by(User.id).first()
    if user is None:
        user = User(
            name="Me",
            email="me@local",
            password_hash=generate_password_hash(app.config.get("INITIAL_PASSWORD") or DEFAULT_PASSWORD),
        )
        db.session.add(user)
        db.session.commit()
    app.config["USER_ID"] = user.id

    if AssetType.query.count() == 0:
        db.session.add_all([AssetType(name=n) for n in ASSET_TYPES])
        db.session.commit()

    if app.config.get("SEED_STARTER_DATA") and Category.query.filter_by(user_id=user.id).count() == 0:
        _seed_starter(user.id)


def _seed_starter(user_id):
    for i, (name, group, percent, subs) in enumerate(STARTER_EXPENSES):
        main = Category(user_id=user_id, kind="expense", name=name, group_tag=group, color=COLORS[i % len(COLORS)])
        db.session.add(main)
        db.session.flush()  # gives main.id for the subcategories
        for sub in subs:
            db.session.add(Category(user_id=user_id, kind="expense", parent_id=main.id, name=sub, group_tag=group))
        db.session.add(BudgetTemplate(user_id=user_id, category_id=main.id, percent=Decimal(percent)))

    for i, name in enumerate(STARTER_INCOME):
        db.session.add(Category(user_id=user_id, kind="income", name=name, color=COLORS[(i + 4) % len(COLORS)]))

    if Account.query.filter_by(user_id=user_id).count() == 0:
        for name, kind in STARTER_ACCOUNTS:
            db.session.add(Account(user_id=user_id, name=name, type=kind, opening_balance=0))
    db.session.commit()
