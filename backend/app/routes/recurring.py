from datetime import date

from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import Account, Category, RecurringRule, db
from ..services import recurring_service as svc
from ..utils import ApiError, first_due, money, parse_date

bp = Blueprint("recurring", __name__)


def _normalize(data, current=None):
    """Validate the body; returns column values. next_due_date is recomputed when the schedule changes."""
    def pick(key, default=None):
        return data.get(key, getattr(current, key, default))

    name = (pick("name") or "").strip()[:100]
    if not name:
        raise ApiError("name is required")
    kind = pick("kind")
    if kind not in ("income", "expense", "transfer"):
        raise ApiError("kind must be income, expense or transfer")
    frequency = pick("frequency")
    if frequency not in ("monthly", "yearly"):
        raise ApiError("frequency must be monthly or yearly")
    try:
        day = int(pick("day_of_month", 1) or 1)
    except (TypeError, ValueError):
        raise ApiError("day_of_month must be a number")
    if not 1 <= day <= 31:
        raise ApiError("day_of_month must be between 1 and 31")
    month_of_year = None
    if frequency == "yearly":
        try:
            month_of_year = int(pick("month_of_year"))
        except (TypeError, ValueError):
            raise ApiError("month_of_year is required for a yearly item")
        if not 1 <= month_of_year <= 12:
            raise ApiError("month_of_year must be between 1 and 12")

    account = get_owned(Account, pick("account_id"), "Account")
    cat = to_account = None
    if kind == "transfer":
        to_account = get_owned(Account, pick("to_account_id"), "Destination account")
        if to_account.id == account.id:
            raise ApiError("Choose two different accounts")
    else:
        cat = get_owned(Category, pick("category_id"), "Category")
        if cat.kind != kind:
            raise ApiError(f"'{cat.name}' is not an {kind} category")

    start = parse_date(pick("start_date") or date.today(), "start_date")
    end = parse_date(pick("end_date"), "end_date") if pick("end_date") else None

    values = {
        "name": name, "kind": kind, "frequency": frequency, "day_of_month": day,
        "month_of_year": month_of_year, "account_id": account.id, "category_id": cat.id if cat else None,
        "to_account_id": to_account.id if to_account else None,
        "amount": money(pick("amount")), "start_date": start, "end_date": end,
        "auto_post": bool(pick("auto_post", False)),
    }

    schedule_changed = current is None or any(
        (getattr(current, k) != values[k]) for k in ("frequency", "day_of_month", "month_of_year", "start_date")
    )
    if data.get("next_due_date"):
        values["next_due_date"] = parse_date(data["next_due_date"], "next_due_date")
    elif schedule_changed:
        # Never back-fill the past by accident: the first due date is today or later.
        values["next_due_date"] = first_due(frequency, day, month_of_year, max(start, date.today()))
    return values


@bp.get("/")
def list_rules():
    rules = RecurringRule.query.filter_by(user_id=uid()).order_by(RecurringRule.next_due_date, RecurringRule.name).all()
    cats, accs = svc.name_maps(uid())
    monthly, yearly = svc.equivalents(rules)
    return jsonify({
        "items": [svc.rule_dict(r, cats, accs) for r in rules],
        "monthly_equivalent": monthly,
        "yearly_equivalent": yearly,
    })


@bp.post("/")
def create_rule():
    rule = RecurringRule(user_id=uid(), **_normalize(json_body()))
    db.session.add(rule)
    db.session.commit()
    cats, accs = svc.name_maps(uid())
    return jsonify(svc.rule_dict(rule, cats, accs)), 201


@bp.put("/<int:rule_id>")
def update_rule(rule_id):
    rule = get_owned(RecurringRule, rule_id, "Fixed item")
    data = json_body()
    was_active = rule.is_active
    for key, value in _normalize(data, rule).items():
        setattr(rule, key, value)
    if "is_active" in data:
        rule.is_active = bool(data["is_active"])
    if rule.is_active and not was_active and rule.next_due_date < date.today():
        # switching an old item back on must not back-post everything it missed while it was off
        rule.next_due_date = first_due(rule.frequency, rule.day_of_month, rule.month_of_year, date.today())
    db.session.commit()
    cats, accs = svc.name_maps(uid())
    return jsonify(svc.rule_dict(rule, cats, accs))


@bp.delete("/<int:rule_id>")
def delete_rule(rule_id):
    """Stop the rule. Transactions it already posted are kept."""
    rule = get_owned(RecurringRule, rule_id, "Fixed item")
    rule.is_active = False
    rule.auto_post = False
    db.session.commit()
    return "", 204


@bp.post("/generate")
def generate():
    """Post all auto-post items that are due (the app calls this when it opens)."""
    until = parse_date(request.args["until"], "until") if request.args.get("until") else None
    return jsonify({"created": svc.generate_due(uid(), until)})


@bp.post("/<int:rule_id>/post")
def post_now(rule_id):
    """Pay/receive the next occurrence now (for items that are not auto-post)."""
    rule = get_owned(RecurringRule, rule_id, "Fixed item")
    if not rule.is_active:
        raise ApiError("This fixed item is switched off")
    data = request.get_json(silent=True) or {}
    trx_date = parse_date(data.get("trx_date") or date.today(), "trx_date")
    svc.post_occurrence(rule, uid(), trx_date)
    svc.advance(rule)
    db.session.commit()
    cats, accs = svc.name_maps(uid())
    return jsonify(svc.rule_dict(rule, cats, accs))


@bp.post("/<int:rule_id>/skip")
def skip(rule_id):
    """Skip the next occurrence without posting anything."""
    rule = get_owned(RecurringRule, rule_id, "Fixed item")
    svc.advance(rule)
    db.session.commit()
    cats, accs = svc.name_maps(uid())
    return jsonify(svc.rule_dict(rule, cats, accs))
