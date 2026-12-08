from fastapi import HTTPException

from app.models.categories import Category
from app.models.goods import Goods


def require_category(db, category_id):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(404, "分类不存在")
    return category


def list_categories(db, enabled_only=False):
    query = db.query(Category)
    if enabled_only:
        query = query.filter(Category.is_enabled.is_(True))
    rows = query.order_by(Category.sort, Category.id).all()
    nodes = {row.id: {"id": row.id, "name": row.name, "parent_id": row.parent_id,
             "image_url": row.image_url, "filter_attrs": row.filter_attrs,
             "sort": row.sort, "is_enabled": row.is_enabled,
             "level": 1 if row.parent_id is None else 2, "parent_name": None, "children": []} for row in rows}
    roots = []
    for row in rows:
        if row.parent_id is None:
            roots.append(nodes[row.id])
        elif row.parent_id in nodes:
            nodes[row.id]["parent_name"] = nodes[row.parent_id]["name"]
            nodes[row.parent_id]["children"].append(nodes[row.id])
    return {"items": roots}


def validate_parent(db, data, category=None):
    parent_id = data.parent_id
    if parent_id is None:
        if category and category.parent_id is not None and db.query(Goods.id).filter(Goods.category_id == category.id).first():
            raise HTTPException(400, "分类下有商品，不能改为一级分类")
        return
    if category and parent_id == category.id:
        raise HTTPException(400, "上级分类不能是自己")
    parent = require_category(db, parent_id)
    if parent.parent_id is not None:
        raise HTTPException(400, "上级必须为一级分类，最多支持两级")
    if category and db.query(Category.id).filter(Category.parent_id == category.id).first():
        raise HTTPException(400, "请先处理子分类后再修改上级")


def save_category(db, data, category_id=None):
    category = require_category(db, category_id) if category_id else Category()
    validate_parent(db, data, category if category_id else None)
    values = data.model_dump(mode="json")
    if data.parent_id is None:
        values["filter_attrs"] = None
    for name, value in values.items():
        setattr(category, name, value)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def delete_category(db, category_id):
    category = require_category(db, category_id)
    if db.query(Category.id).filter(Category.parent_id == category_id).first():
        raise HTTPException(400, "请先删除子分类")
    if db.query(Goods.id).filter(Goods.category_id == category_id).first():
        raise HTTPException(400, "分类下存在商品，无法删除")
    db.delete(category)
    db.commit()
    return {"message": "删除成功", "id": category_id}
