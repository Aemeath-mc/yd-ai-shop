from decimal import Decimal
from itertools import product

from fastapi import HTTPException

from app.models.categories import Category
from app.models.goods import Goods
from app.models.order_item import OrderItem
from app.service.category_service import require_category
from app.service.user_service import _escape_like


def require_goods(db, goods_id):
    goods = db.get(Goods, goods_id)
    if not goods:
        raise HTTPException(404, "商品不存在")
    return goods


def list_goods(db, page, limit, keyword=None, category_id=None):
    query = db.query(Goods)
    if keyword and keyword.strip():
        query = query.filter(Goods.name.ilike(f"%{_escape_like(keyword.strip())}%", escape="\\"))
    if category_id:
        category = db.get(Category, category_id)
        if category and category.parent_id is None:
            query = query.filter(Goods.category_id.in_(db.query(Category.id).filter(Category.parent_id == category_id)))
        else:
            query = query.filter(Goods.category_id == category_id)
    return {"total": query.count(), "page": page, "limit": limit,
            "items": query.order_by(Goods.id.desc()).offset((page - 1) * limit).limit(limit).all()}


def validate_skus(specs, skus):
    if not skus:
        raise HTTPException(400, "请至少填写一条 SKU")
    names = [item["name"] for item in specs or []]
    if len(names) != len(set(names)):
        raise HTTPException(400, "规格名称不能重复")
    combinations = product(*[[f"{item['name']}:{value}" for value in item["values"]] for item in specs or []])
    expected = {" / ".join(parts) for parts in combinations} if specs else {""}
    actual = [item["spec"] for item in skus]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise HTTPException(400, "SKU 必须完整且唯一地对应所有规格组合")


def save_goods(db, data, goods_id=None):
    goods = require_goods(db, goods_id) if goods_id else Goods(sales=0)
    values = data.model_dump(exclude_unset=bool(goods_id), mode="json")
    category = require_category(db, values.get("category_id", goods.category_id))
    if category.parent_id is None:
        raise HTTPException(400, "商品只能挂在二级分类下")
    specs = values.get("specs", goods.specs)
    skus = values.get("skus", goods.skus)
    validate_skus(specs, skus)
    for name, value in values.items():
        setattr(goods, name, value)
    goods.min_price = min(Decimal(str(item["price"])) for item in skus)
    db.add(goods)
    db.commit()
    db.refresh(goods)
    return goods


def delete_goods(db, goods_id):
    goods = require_goods(db, goods_id)
    if db.query(OrderItem.id).filter(OrderItem.goods_id == goods_id).first():
        raise HTTPException(400, "商品已有订单，请改为下架")
    db.delete(goods)
    db.commit()
    return {"message": "删除成功", "id": goods_id}
