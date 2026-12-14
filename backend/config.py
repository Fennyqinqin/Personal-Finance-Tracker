"""App configuration. Secrets come from backend/.env (never commit that file)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing {name} in backend/.env (needed when DB_SERVER is set)")
    return value


def build_db_url():
    """SQL Server when DB_SERVER is set, otherwise a local SQLite file."""
    server = os.getenv("DB_SERVER", "").strip()

    if not server:
        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(exist_ok=True)
        return f"sqlite:///{(instance_dir / 'finance.db').as_posix()}"

    from sqlalchemy.engine import URL  # imported here so SQLite-only use stays light

    query = {
        "driver": os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server"),
        "TrustServerCertificate": "yes",
    }
    port = os.getenv("DB_PORT", "").strip()
    common = dict(
        host=server,
        port=int(port) if port else None,
        database=_required("DB_NAME"),
    )

    if os.getenv("DB_TRUSTED", "").strip() == "1":  # Windows authentication
        query["trusted_connection"] = "yes"
        return URL.create("mssql+pyodbc", query=query, **common)

    # URL.create escapes special characters (@ # : /) in the password for you
    return URL.create(
        "mssql+pyodbc",
        username=_required("DB_USER"),
        password=_required("DB_PASSWORD"),
        query=query,
        **common,
    )


def describe_db():
    """Safe text for the console. Never prints the server address or password."""
    if os.getenv("DB_SERVER", "").strip():
        return f"SQL Server, database '{os.getenv('DB_NAME', '')}'"
    return "SQLite file (backend/instance/finance.db)"


def _secret_key():
    """Signs login tokens. Set SECRET_KEY in .env, or one is created once in backend/instance/secret.key."""
    value = os.getenv("SECRET_KEY", "").strip()
    if value:
        return value
    import secrets

    instance_dir = BASE_DIR / "instance"
    instance_dir.mkdir(exist_ok=True)
    path = instance_dir / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


class Config:
    SECRET_KEY = _secret_key()
    AUTH_REQUIRED = os.getenv("AUTH_REQUIRED", "1") != "0"  # 0 = no login (only for a PC nobody else can reach)
    TOKEN_DAYS = int(os.getenv("TOKEN_DAYS", "30") or 30)  # how long one sign-in lasts
    INITIAL_PASSWORD = os.getenv("INITIAL_PASSWORD", "").strip()  # password of the very first start
    SQLALCHEMY_DATABASE_URI = build_db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SEED_STARTER_DATA = os.getenv("SEED_STARTER_DATA", "1") == "1"
    JSON_SORT_KEYS = False
