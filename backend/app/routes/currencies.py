from flask import Blueprint, jsonify, request

from ..helpers import json_body, uid
from ..services import fx_service as fx
from ..services import market_service
from ..utils import parse_date
from datetime import date

bp = Blueprint("currencies", __name__)


@bp.get("/")
def overview():
    return jsonify(fx.list_rates(uid()))


@bp.get("/rate")
def rate():
    """Rate used for a currency on a date (the transaction form pre-fills with this)."""
    code = fx.clean_code(request.args.get("currency"))
    on = parse_date(request.args.get("date") or date.today(), "date")
    return jsonify({"currency": code, "rate": fx.rate_on(uid(), code, on)})


@bp.post("/")
def add_rate():
    d = json_body()
    row = fx.set_rate(uid(), d.get("currency_code"), d.get("rate"), parse_date(d.get("rate_date") or date.today(), "date"))
    return jsonify({"id": row.id}), 201


@bp.delete("/<int:rate_id>")
def remove_rate(rate_id):
    fx.delete_rate(rate_id)
    return "", 204


@bp.post("/auto-update")
def auto_update():
    """Fetch today's rates for every currency you use (needs internet on the computer running the backend)."""
    return jsonify(market_service.update_rates(uid()))
