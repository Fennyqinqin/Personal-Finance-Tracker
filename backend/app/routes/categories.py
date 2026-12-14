from flask import Blueprint, jsonify, request

from ..helpers import get_owned, json_body, uid
from ..models import BudgetTemplate, Category, db
from ..utils import ApiError

bp = Blueprint("categories", __name__)
KINDS = ("income", "expense")
GROUP_TAGS = (None, "need", "want", "saving")


def to_dict(c):
    return {
        "id": c.id, "kind": c.kind, "parent_id": c.parent_id, "name": c.name,
        "group_tag": c.group_tag, "color": c.color, "is_active": c.is_active,
    }


def build_tree(cats):
    """Main categories with their subcategories in `children`."""
    children = {}
    for c in cats:
        if c.parent_id is not None:
            children.setdefault(c.parent_id, []).append(c)
    tree = []
    for c in cats:
        if c.parent_id is None:
            d = to_dict(c)
            d["children"] = [to_dict(s) for s in sorted(children.get(c.id, []), key=lambda x: x.name.lower())]
            tree.append(d)
    return sorted(tree, key=lambda d: d["name"].lower())


def _check_parent(parent_id, kind, self_id=None):
    if not parent_id:
        return None
    parent = get_owned(Category, parent_id, "Parent category")
    if parent.parent_id is not None:
        raise ApiError("Only two levels are supported: a subcategory cannot have its own subcategories")
    if parent.kind != kind:
        raise ApiError("A subcategory must have the same kind (income/expense) as its main category")
    if self_id is not None and parent.id == self_id:
        raise ApiError("A category cannot be its own parent")
    return parent.id


def _duplicate(kind, parent_id, name, exclude_id=None):
    siblings = Category.query.filter_by(user_id=uid(), kind=kind, parent_id=parent_id).all()
    for s in siblings:
        if s.name.strip().lower() == name.lower() and s.id != exclude_id:
            return s
    return None


@bp.get("/")
def list_categories():
    q = Category.query.filter_by(user_id=uid())
    if request.args.get("include_inactive") != "1":
        q = q.filter_by(is_active=True)
    kind = request.args.get("kind")
    if kind in KINDS:
        q = q.filter_by(kind=kind)
    return jsonify(build_tree(q.all()))


@bp.post("/")
def create_category():
    data = json_body()
    kind = data.get("kind")
    name = (data.get("name") or "").strip()[:100]
    if kind not in KINDS:
        raise ApiError("kind must be income or expense")
    if not name:
        raise ApiError("name is required")
    if data.get("group_tag") not in GROUP_TAGS:
        raise ApiError("group_tag must be need, want or saving")
    parent_id = _check_parent(data.get("parent_id"), kind)

    existing = _duplicate(kind, parent_id, name)
    if existing is not None:
        if existing.is_active:
            raise ApiError(f"'{name}' already exists here", 409)
        existing.is_active = True  # bring back a deleted category instead of creating a twin
        existing.group_tag = data.get("group_tag") or existing.group_tag
        existing.color = data.get("color") or existing.color
        db.session.commit()
        return jsonify(to_dict(existing)), 201

    cat = Category(
        user_id=uid(), kind=kind, parent_id=parent_id, name=name,
        group_tag=data.get("group_tag"), color=data.get("color"),
    )
    db.session.add(cat)
    db.session.commit()
    return jsonify(to_dict(cat)), 201


@bp.put("/<int:cat_id>")
def update_category(cat_id):
    cat = get_owned(Category, cat_id, "Category")
    data = json_body()
    if "name" in data:
        name = (data["name"] or "").strip()[:100]
        if not name:
            raise ApiError("name cannot be empty")
        dup = _duplicate(cat.kind, cat.parent_id, name, exclude_id=cat.id)
        if dup is not None:
            raise ApiError(f"'{name}' already exists here", 409)
        cat.name = name
    if "group_tag" in data:
        if data["group_tag"] not in GROUP_TAGS:
            raise ApiError("group_tag must be need, want or saving")
        cat.group_tag = data["group_tag"]
    if "color" in data:
        cat.color = data["color"]
    if "parent_id" in data and (data["parent_id"] or None) != cat.parent_id:
        new_parent = _check_parent(data["parent_id"], cat.kind, self_id=cat.id)
        if new_parent is not None and Category.query.filter_by(parent_id=cat.id).count() > 0:
            raise ApiError("This category has subcategories, so it cannot become a subcategory itself")
        cat.parent_id = new_parent
    db.session.commit()
    return jsonify(to_dict(cat))


@bp.post("/<int:cat_id>/restore")
def restore_category(cat_id):
    """Unhide a category. A main category brings back its subcategories; a subcategory brings back its main one."""
    cat = get_owned(Category, cat_id, "Category")
    ids = [cat.id]
    if cat.parent_id is None:
        ids += [c.id for c in Category.query.filter_by(user_id=uid(), parent_id=cat.id).all()]
    else:
        ids.append(cat.parent_id)
    Category.query.filter(Category.id.in_(ids)).update({"is_active": True}, synchronize_session=False)
    db.session.commit()
    return jsonify({"id": cat.id, "is_active": True})


@bp.delete("/<int:cat_id>")
def delete_category(cat_id):
    """Soft delete: old transactions keep their category, new ones cannot use it."""
    cat = get_owned(Category, cat_id, "Category")
    ids = [cat.id] + [c.id for c in Category.query.filter_by(user_id=uid(), parent_id=cat.id).all()]
    Category.query.filter(Category.id.in_(ids)).update({"is_active": False}, synchronize_session=False)
    BudgetTemplate.query.filter(BudgetTemplate.category_id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return "", 204
