from flask import Blueprint, jsonify, request

from ..helpers import json_body, uid
from ..services import loan_service as svc

bp = Blueprint("loans", __name__)


@bp.get("/")
def list_loans():
    return jsonify(svc.overview(uid(), include_hidden=request.args.get("include_hidden") == "1"))


@bp.post("/")
def create_loan():
    loan = svc.create_loan(uid(), json_body())
    return jsonify({"id": loan.id, "account_id": loan.account_id}), 201


@bp.put("/<int:loan_id>")
def update_loan(loan_id):
    svc.update_loan(uid(), loan_id, json_body())
    return jsonify({"ok": True})


@bp.post("/<int:loan_id>/restore")
def restore(loan_id):
    svc.restore_loan(uid(), loan_id)
    return jsonify({"ok": True})


@bp.delete("/<int:loan_id>")
def delete_loan(loan_id):
    svc.remove_loan(uid(), loan_id)
    return "", 204


@bp.post("/<int:loan_id>/pay")
def pay(loan_id):
    row = svc.pay(uid(), loan_id, json_body())
    return jsonify({"id": row.id}), 201


@bp.post("/<int:loan_id>/borrow")
def borrow(loan_id):
    svc.borrow_more(uid(), loan_id, json_body())
    return jsonify({"ok": True}), 201


@bp.get("/<int:loan_id>/payments")
def payments(loan_id):
    return jsonify({"items": svc.payment_history(uid(), loan_id)})


@bp.delete("/payments/<int:payment_id>")
def delete_payment(payment_id):
    svc.delete_payment(uid(), payment_id)
    return "", 204
