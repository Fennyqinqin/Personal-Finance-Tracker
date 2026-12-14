from flask import Blueprint, jsonify, request

from ..helpers import json_body, uid
from ..services import goal_service as svc

bp = Blueprint("goals", __name__)


@bp.get("/")
def list_goals():
    return jsonify(svc.overview(uid(), include_hidden=request.args.get("include_hidden") == "1"))


@bp.post("/")
def create_goal():
    return jsonify({"id": svc.create(uid(), json_body()).id}), 201


@bp.put("/<int:goal_id>")
def update_goal(goal_id):
    svc.update(uid(), goal_id, json_body())
    return jsonify({"ok": True})


@bp.post("/<int:goal_id>/add")
def add_saving(goal_id):
    svc.add_saving(uid(), goal_id, json_body())
    return jsonify({"ok": True}), 201


@bp.post("/<int:goal_id>/restore")
def restore(goal_id):
    svc.set_active(uid(), goal_id, True)
    return jsonify({"ok": True})


@bp.delete("/<int:goal_id>")
def hide_goal(goal_id):
    svc.set_active(uid(), goal_id, False)
    return "", 204
