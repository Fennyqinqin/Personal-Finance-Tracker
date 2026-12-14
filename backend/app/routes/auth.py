"""Login. One owner account; a signed token (valid TOKEN_DAYS days) is sent with every request."""
import time

from flask import Blueprint, current_app, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from ..helpers import json_body, uid
from ..models import User, db
from ..seed import DEFAULT_PASSWORD
from ..utils import ApiError

bp = Blueprint("auth", __name__)

PUBLIC_PATHS = {"/api/health", "/api/auth/login"}
MAX_FAILS, LOCK_SECONDS = 5, 60
_fails = {}  # ip -> [count, locked_until]


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="finance-login")


def _fingerprint(user):
    return (user.password_hash or "")[-10:]  # changing the password signs every old token out


def make_token(user):
    return _serializer().dumps({"uid": user.id, "fp": _fingerprint(user)})


def user_from_token(token):
    try:
        data = _serializer().loads(token, max_age=current_app.config["TOKEN_DAYS"] * 86400)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("uid"))
    if user is None or data.get("fp") != _fingerprint(user):
        return None
    return user


def check_request():
    """Called before every /api request (see create_app)."""
    if not current_app.config.get("AUTH_REQUIRED", True):
        return
    if request.method == "OPTIONS" or not request.path.startswith("/api/") or request.path in PUBLIC_PATHS:
        return
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    user = user_from_token(token) if token else None
    if user is None or user.id != uid():
        raise ApiError("Please sign in", 401, "auth")


def _owner():
    return db.session.get(User, uid())


def _me(user):
    return {
        "name": user.name, "email": user.email, "base_currency": user.base_currency,
        "default_password": check_password_hash(user.password_hash, DEFAULT_PASSWORD),
    }


@bp.post("/login")
def login():
    d = json_body()
    ip = request.remote_addr or "?"
    count, locked_until = _fails.get(ip, [0, 0])
    if locked_until > time.time():
        raise ApiError(f"Too many wrong attempts. Try again in {int(locked_until - time.time()) + 1} seconds", 429)
    user = _owner()
    email = (d.get("email") or "").strip().lower()
    ok = user is not None and check_password_hash(user.password_hash, d.get("password") or "") \
        and (not email or email == (user.email or "").lower())
    if not ok:
        count += 1
        _fails[ip] = [0, time.time() + LOCK_SECONDS] if count >= MAX_FAILS else [count, 0]
        raise ApiError("Wrong email or password", 401)
    _fails.pop(ip, None)
    return jsonify({"token": make_token(user), "user": _me(user)})


@bp.get("/me")
def me():
    return jsonify(_me(_owner()))


@bp.post("/change-password")
def change_password():
    d = json_body()
    user = _owner()
    if not check_password_hash(user.password_hash, d.get("current_password") or ""):
        raise ApiError("Your current password is not correct")
    new = d.get("new_password") or ""
    if len(new) < 8:
        raise ApiError("The new password needs at least 8 characters")
    if new == DEFAULT_PASSWORD:
        raise ApiError("Choose a different password")
    user.password_hash = generate_password_hash(new)
    db.session.commit()
    return jsonify({"token": make_token(user), "user": _me(user)})  # the new token keeps this browser signed in


@bp.put("/profile")
def profile():
    d = json_body()
    user = _owner()
    name = (d.get("name") or "").strip()[:100]
    email = (d.get("email") or "").strip()[:150]
    if not name or "@" not in email:
        raise ApiError("Enter your name and a valid email")
    user.name, user.email = name, email
    db.session.commit()
    return jsonify(_me(user))
