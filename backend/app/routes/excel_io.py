from datetime import date

from flask import Blueprint, jsonify, request, send_file

from ..helpers import uid
from ..services import excel_service as svc
from ..utils import ApiError

bp = Blueprint("excel", __name__)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@bp.get("/template")
def template():
    return send_file(svc.template_workbook(), mimetype=XLSX, as_attachment=True, download_name="import_template.xlsx")


@bp.get("/export")
def export():
    name = f"finance_export_{date.today().isoformat()}.xlsx"
    return send_file(svc.export_workbook(uid()), mimetype=XLSX, as_attachment=True, download_name=name)


@bp.post("/import")
def import_file():
    """multipart/form-data: file=<xlsx|csv>, dry_run=1 (preview, default) or 0 (save)."""
    file = request.files.get("file")
    if file is None or not file.filename:
        raise ApiError("Choose a file to import")
    dry_run = request.form.get("dry_run", "1") != "0"
    create_missing = request.form.get("create_missing", "1") != "0"
    return jsonify(svc.import_transactions(uid(), file, dry_run=dry_run, create_missing=create_missing))
