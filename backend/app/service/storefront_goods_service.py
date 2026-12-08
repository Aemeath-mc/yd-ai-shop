from fastapi import HTTPException
from decimal import Decimal, InvalidOperation

from sqlalchemy import Numeric, case, cast, column, exists, func, literal, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import aliased

from app.models.categories import Category
from app.models.goods import Goods
from app.service.user_service import _escape_like


def list_goods(db, page, limit, keyword=None, category_id=None, sort="default", filters=None,
               min_price=None, max_price=None, in_stock=False, exclude_goods_ids=None, guide_filters=False):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "最低价不能高于最高价")
    parent = aliased(Category)
    query = (
        db.query(Goods)
        .join(Category, Goods.category_id == Category.id)
        .join(parent, Category.parent_id == parent.id)
        .filter(
            Goods.is_on_shelf.is_(True),
            Category.is_enabled.is_(True),
            parent.is_enabled.is_(True),
            parent.parent_id.is_(None),
        )
    )
    category = None
    filter_attrs = []
    if category_id is not None:
        category = db.get(Category, category_id)
        if category is None or not category.is_enabled:
            raise HTTPException(404, "分类不存在或未启用")
        if category.parent_id is None:
            query = query.filter(Category.parent_id == category_id)
        else:
            category_parent = db.get(Category, category.parent_id)
            if category_parent is None or not category_parent.is_enabled:
                raise HTTPException(404, "分类不存在或未启用")
            query = query.filter(Goods.category_id == category_id)
            filter_attrs = category.filter_attrs or []
    if keyword and keyword.strip():
        query = query.filter(
            Goods.name.ilike(f"%{_escape_like(keyword.strip())}%", escape="\\")
        )
    if exclude_goods_ids:
        query = query.filter(Goods.id.notin_(exclude_goods_ids))
    if filters and not guide_filters:
        if category is None or category.parent_id is None:
            raise HTTPException(400, "请先选择二级分类，再筛选规格")
        allowed = {attribute["name"]: attribute["values"] for attribute in filter_attrs}
        for name, value in filters.items():
            if name not in allowed or value not in allowed[name]:
                raise HTTPException(400, f"筛选属性或可选值无效：{name}")
    if filters or min_price is not None or max_price is not None or in_stock:
        sku = func.jsonb_array_elements(
            func.coalesce(Goods.skus.cast(JSONB), literal("[]").cast(JSONB))
        ).table_valued(column("value", JSONB)).alias("sku")
        sku_spec = " / " + sku.c.value["spec"].astext + " / "
        conditions = [
            sku_spec.like(f"%{_escape_like(f' / {name}:{value} / ')}%", escape="\\")
            for name, value in (filters or {}).items()
        ]
        price_text = sku.c.value["price"].astext
        stock_text = sku.c.value["stock"].astext
        price = case((price_text.op("~")(r"^[0-9]{1,10}(\.[0-9]{1,2})?$"), cast(price_text, Numeric)), else_=None)
        stock = case((stock_text.op("~")(r"^[0-9]{1,10}$"), cast(stock_text, Numeric)), else_=None)
        if min_price is not None or max_price is not None or in_stock:
            conditions.append(price.is_not(None))
        if min_price is not None:
            conditions.append(price >= min_price)
        if max_price is not None:
            conditions.append(price <= max_price)
        if in_stock:
            conditions.append(stock > 0)
        query = query.filter(exists(select(1).select_from(sku).where(*conditions)))
    orderings = {
        "default": (Goods.id.desc(),),
        "sales": (Goods.sales.desc(), Goods.id.desc()),
        "newest": (Goods.created_at.desc().nulls_last(), Goods.id.desc()),
    }
    total = query.count()
    items = query.order_by(*orderings[sort]).offset((page - 1) * limit).limit(limit).all()
    if min_price is not None or max_price is not None or in_stock:
        items = [
            {**item.__dict__, "min_price": min(Decimal(str(sku["price"])) for sku in matching_skus(
                item, filters, min_price, max_price, in_stock)),
             "matching_specs": [sku.get("spec", "") for sku in matching_skus(item, filters, min_price, max_price, in_stock)]}
            for item in items
        ]
    return {"total": total, "page": page, "limit": limit,
            "filter_attrs": filter_attrs, "items": items}


def matching_skus(goods, filters=None, min_price=None, max_price=None, in_stock=False):
    matches = []
    for sku in goods.skus or []:
        try:
            price = Decimal(str(sku.get("price")))
            stock = int(sku.get("stock", 0))
        except (ValueError, TypeError, InvalidOperation):
            continue
        if not price.is_finite() or price < 0 or (in_stock and stock <= 0):
            continue
        if min_price is not None and price < min_price or max_price is not None and price > max_price:
            continue
        parts = {part.strip() for part in sku.get("spec", "").split("/") if part.strip()}
        if all(f"{name}:{value}" in parts for name, value in (filters or {}).items()):
            matches.append(sku)
    return matches


def get_goods_detail(db, goods_id):
    parent = aliased(Category)
    goods = (
        db.query(Goods)
        .join(Category, Goods.category_id == Category.id)
        .join(parent, Category.parent_id == parent.id)
        .filter(Goods.id == goods_id, Goods.is_on_shelf.is_(True),
                Category.is_enabled.is_(True), parent.is_enabled.is_(True))
        .first()
    )
    if not goods:
        raise HTTPException(404, "商品不存在或已下架")
    return goods
