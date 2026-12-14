from datetime import date

from flask import Blueprint, jsonify, request, send_file

from ..helpers import uid
from ..services import report_service as svc
from ..services import yearly_service
from ..utils import date_range_from, month_bounds, year_month_from

bp = Blueprint("reports", __name__)


def _span():
    """?start=&end= wins; otherwise ?year=&month= (default: this month). Returns (first, next_day)."""
    custom = date_range_from(request.args)
    if custom:
        return custom
    return month_bounds(*year_month_from(request.args))


def _months():
    try:
        return min(max(int(request.args.get("months") or 12), 1), 60)
    except ValueError:
        return 12


@bp.get("/dashboard")
def dashboard():
    first, nxt = _span()
    return jsonify(svc.dashboard(uid(), first, nxt))


@bp.get("/summary")
def summary():
    first, nxt = _span()
    return jsonify(svc.summary(uid(), first, nxt))


@bp.get("/by-category")
def by_category():
    first, nxt = _span()
    kind = request.args.get("kind", "expense")
    return jsonify(svc.by_category(uid(), first, nxt, kind if kind in ("income", "expense") else "expense"))


@bp.get("/by-group")
def by_group():
    first, nxt = _span()
    return jsonify(svc.by_group(uid(), first, nxt))


@bp.get("/monthly-trend")
def monthly_trend():
    return jsonify(svc.monthly_trend(uid(), _months()))


@bp.get("/net-worth")
def net_worth():
    return jsonify({"current": svc.net_worth(uid()), "trend": svc.net_worth_trend(uid(), _months())})


def _year():
    try:
        return int(request.args.get("year") or date.today().year)
    except ValueError:
        return date.today().year


@bp.get("/yearly")
def yearly():
    return jsonify(yearly_service.yearly(uid(), _year()))


@bp.get("/yearly/export")
def yearly_export():
    year = _year()
    return send_file(
        yearly_service.workbook(uid(), year),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=f"yearly_summary_{year}.xlsx",
    )
