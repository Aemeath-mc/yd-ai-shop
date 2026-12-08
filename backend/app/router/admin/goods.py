from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.goods import GoodsCreateIn, GoodsUpdateIn, GoodsOut, GoodsPageOut
from app.service import goods_service
from app.utils.deps import get_current_admin

router = APIRouter(prefix="/admin/goods", tags=["admin/goods"], dependencies=[Depends(get_current_admin)])


@router.get("", response_model=GoodsPageOut)
def read_goods(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100), keyword: str | None = Query(None, max_length=100), category_id: int | None = Query(None, gt=0), db: Session = Depends(get_db)):
    """1. 过滤搜索、分类、分页；2. 一级含子类，统计后分页；3. 返回商品和总数。"""
    return goods_service.list_goods(db, page, limit, keyword, category_id)


@router.get("/{goods_id}", response_model=GoodsOut)
def read_goods_detail(goods_id: int, db: Session = Depends(get_db)):
    return goods_service.require_goods(db, goods_id)


@router.post("", response_model=GoodsOut, status_code=201)
def create_goods(data: GoodsCreateIn, db: Session = Depends(get_db)):
    """1. 过滤名称、二级分类、规格和SKU；2. 校验组合，计算最低价后单表入库；3. 返回商品。"""
    return goods_service.save_goods(db, data)


@router.post("/{goods_id}/update", response_model=GoodsOut)
def update_goods(goods_id: int, data: GoodsUpdateIn, db: Session = Depends(get_db)):
    """1. 获取编号和实际传入字段；2. 复用分类、SKU校验并重算最低价；3. 返回更新记录。"""
    return goods_service.save_goods(db, data, goods_id)


@router.post("/{goods_id}/delete")
def delete_goods(goods_id: int, db: Session = Depends(get_db)):
    """1. 获取编号；2. 检查订单引用后删除；3. 返回删除结果。"""
    return goods_service.delete_goods(db, goods_id)
