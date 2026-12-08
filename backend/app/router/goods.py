from typing import Literal
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.storefront_goods import StorefrontGoodsDetailOut, StorefrontGoodsFilters, StorefrontGoodsPageOut
from app.service import storefront_goods_service
from app.models.review import GoodsReview
from app.schemas.review import ReviewPageOut

router = APIRouter(prefix="/goods", tags=["goods"])


@router.get("", response_model=StorefrontGoodsPageOut, summary="查询商城商品列表")
def read_goods(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    limit: int = Query(12, ge=1, le=100, description="每页条数"),
    keyword: str | None = Query(None, max_length=100, description="商品名称关键词"),
    category_id: int | None = Query(None, gt=0, description="一级或二级分类 ID"),
    sort: Literal["default", "sales", "newest"] = Query(
        "default", description="default 综合排序；sales 历史销量降序；newest 发布时间降序"
    ),
    filters: str | None = Query(
        None, max_length=2000,
        description='二级分类动态规格，JSON 字符串，例如 {"颜色":"黑色","尺码":"M"}；不传表示不限',
    ),
    min_price: Decimal | None = Query(None, ge=0, max_digits=10, decimal_places=2),
    max_price: Decimal | None = Query(None, ge=0, max_digits=10, decimal_places=2),
    db: Session = Depends(get_db),
):
    """商城首页热销榜、新品上架以及全局商品列表共用，无需登录。"""
    # 1. 获取参数：分页、关键词、分类、排序和二级分类动态规格。
    # 2. 操作数据库：仅查上架商品和启用分类，组合筛选，同一 SKU 匹配全部规格。
    # 3. 返回数据：筛选后的总数、当前页商品及当前二级分类的筛选属性。
    try:
        selected_filters = StorefrontGoodsFilters.model_validate_json(filters).root if filters is not None else None
    except ValidationError:
        raise HTTPException(422, 'filters 必须是 JSON 对象，属性名和可选值必须是字符串')
    return storefront_goods_service.list_goods(
        db, page, limit, keyword, category_id, sort, selected_filters, min_price, max_price
    )


@router.get("/{goods_id}", response_model=StorefrontGoodsDetailOut, summary="查询商城商品详情")
def read_goods_detail(goods_id: int, db: Session = Depends(get_db)):
    return storefront_goods_service.get_goods_detail(db, goods_id)


@router.get("/{goods_id}/reviews", response_model=ReviewPageOut, summary="查询商品评价")
def read_goods_reviews(goods_id: int, page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100), db: Session = Depends(get_db)):
    storefront_goods_service.get_goods_detail(db, goods_id)
    query = db.query(GoodsReview).filter(GoodsReview.goods_id == goods_id)
    return {"total": query.count(), "page": page, "limit": limit,
            "items": query.order_by(GoodsReview.created_at.desc(), GoodsReview.id.desc()).offset((page - 1) * limit).limit(limit).all()}
