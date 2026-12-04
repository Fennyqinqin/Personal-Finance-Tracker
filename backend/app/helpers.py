"""Flask-aware helpers shared by the routes."""
from flask import current_app, request

from .utils import ApiError


def uid():
    """Id of the current user. One user for now; replace with the JWT user when you add login."""
    return current_app.config["USER_ID"]


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be JSON")
    return data


def get_owned(model, obj_id, label="Item"):
    """Load a row that belongs to the current user or raise a clean 4xx error."""
    if obj_id in (None, ""):
        raise ApiError(f"{label} is required")
    try:
        obj_id = int(obj_id)
    except (TypeError, ValueError):
        raise ApiError(f"{label} is invalid")
    obj = model.query.filter_by(id=obj_id, user_id=uid()).first()
    if obj is None:
        raise ApiError(f"{label} not found", 404)
    return obj
