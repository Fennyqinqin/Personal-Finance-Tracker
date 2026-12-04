"""Application factory: builds the Flask app, creates tables, seeds first-run data."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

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

    from .routes import accounts, assets, budgets, categories, excel_io, recurring, reports, transactions

    for module, prefix in (
        (accounts, "/api/accounts"),
        (categories, "/api/categories"),
        (transactions, "/api/transactions"),
        (recurring, "/api/recurring"),
        (budgets, "/api/budgets"),
        (assets, "/api/assets"),
        (reports, "/api/reports"),
        (excel_io, "/api/excel"),
    ):
        app.register_blueprint(module.bp, url_prefix=prefix)

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return jsonify({"error": err.message}), err.status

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
            seed.run(app)
        except Exception as exc:
            print("\nCould not prepare the database:", exc.__class__.__name__)
            print(f"Database setting: {describe_db()}")
            print("Check backend/.env (see .env.example). For SQL Server the database must already exist.\n")
            raise

    _serve_frontend(app)
    return app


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
