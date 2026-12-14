"""Application factory: builds the Flask app, creates tables, seeds first-run data."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import os

from flask import Flask, jsonify, send_from_directory
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS

from config import Config, describe_db

from . import models  # noqa: F401  (registers every table before create_all)
from . import seed
from .models import db
from .utils import ApiError

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class AppJSONProvider(DefaultJSONProvider):
    """Dates -> 'YYYY-MM-DD', Decimal -> number (Flask's default would send both as text)."""

    def default(self, o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        return super().default(o)


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.json = AppJSONProvider(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    db.init_app(app)

    from .routes import accounts, assets, auth, budgets, cards, categories, currencies, excel_io, goals, loans, recurring, reports, transactions

    for module, prefix in (
        (auth, "/api/auth"),
        (accounts, "/api/accounts"),
        (cards, "/api/cards"),
        (currencies, "/api/currencies"),
        (goals, "/api/goals"),
        (loans, "/api/loans"),
        (categories, "/api/categories"),
        (transactions, "/api/transactions"),
        (recurring, "/api/recurring"),
        (budgets, "/api/budgets"),
        (assets, "/api/assets"),
        (reports, "/api/reports"),
        (excel_io, "/api/excel"),
    ):
        app.register_blueprint(module.bp, url_prefix=prefix)

    app.before_request(auth.check_request)

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        body = {"error": err.message}
        if err.code:
            body["code"] = err.code
        return jsonify(body), err.status

    @app.errorhandler(ValueError)
    def handle_value_error(_err):  # e.g. ?account_id=abc
        return jsonify({"error": "A value in the request is not valid"}), 400

    @app.errorhandler(404)
    def handle_404(_err):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(500)
    def handle_500(_err):
        db.session.rollback()
        return jsonify({"error": "Something went wrong on the server. Check the terminal for details."}), 500

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    with app.app_context():
        try:
            db.create_all()  # creates missing tables only; existing tables are left alone
            if os.environ.get("AUTO_MIGRATE", "1") != "0":  # set AUTO_MIGRATE=0 in .env if you change tables by SQL scripts only
                _add_missing_columns()
            seed.run(app)
        except Exception as exc:
            print("\nCould not prepare the database:", exc.__class__.__name__)
            print(f"Database setting: {describe_db()}")
            print("Check backend/.env (see .env.example). For SQL Server the database must already exist.\n")
            raise

    _serve_frontend(app)
    return app


def _add_missing_columns():
    """create_all never changes existing tables, so add the columns that newer versions need."""
    from sqlalchemy import inspect, text

    wanted = [("transactions", "to_amount", "DECIMAL(18,2) NULL"), ("transactions", "amount_base", "DECIMAL(18,2) NULL"),
              ("recurring_rules", "to_account_id", "INT NULL"),
              ("loans", "debt_type", "VARCHAR(10) NOT NULL DEFAULT 'cash'"), ("loans", "asset_id", "INT NULL")]
    inspector = inspect(db.engine)
    sqlite = db.engine.dialect.name == "sqlite"
    for table, column, ddl in wanted:
        if column not in {c["name"] for c in inspector.get_columns(table)}:
            keyword = "ADD COLUMN" if sqlite else "ADD"
            db.session.execute(text(f"ALTER TABLE {table} {keyword} {column} {ddl}"))
            db.session.commit()


def _serve_frontend(app):
    """If you ran `npm run build`, Flask also serves the website, so one command is enough."""
    if not (FRONTEND_DIST / "index.html").exists():
        return

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def website(path):
        if path.startswith("api/"):
            return jsonify({"error": "Not found"}), 404
        target = FRONTEND_DIST / path
        if path and target.is_file():
            return send_from_directory(FRONTEND_DIST, path)
        return send_from_directory(FRONTEND_DIST, "index.html")
