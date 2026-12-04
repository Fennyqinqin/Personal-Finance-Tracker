from flask import Blueprint, jsonify, request

from ..helpers import uid
from ..services import report_service as svc
from ..utils import year_month_from

bp = Blueprint("reports", __name__)


def _months():
    try:
        return min(max(int(request.args.get("months") or 12), 1), 60)
    except ValueError:
        return 12


@bp.get("/dashboard")
def dashboard():
    year, month = year_month_from(request.args)
    return jsonify(svc.dashboard(uid(), year, month))


@bp.get("/summary")
def summary():
    year, month = year_month_from(request.args)
    return jsonify(svc.summary(uid(), year, month))


@bp.get("/by-category")
def by_category():
    year, month = year_month_from(request.args)
    kind = request.args.get("kind", "expense")
    return jsonify(svc.by_category(uid(), year, month, kind if kind in ("income", "expense") else "expense"))


@bp.get("/by-group")
def by_group():
    year, month = year_month_from(request.args)
    return jsonify(svc.by_group(uid(), year, month))


@bp.get("/monthly-trend")
def monthly_trend():
    return jsonify(svc.monthly_trend(uid(), _months()))


@bp.get("/net-worth")
def net_worth():
    return jsonify({"current": svc.net_worth(uid()), "trend": svc.net_worth_trend(uid(), _months())})
