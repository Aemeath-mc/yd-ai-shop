from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.order import OrderStatus, OrderOut, OrderDetailOut, OrderPageOut
from app.service import order_service
from app.utils.deps import get_current_admin

router = APIRouter(prefix="/admin/orders", tags=["admin/orders"], dependencies=[Depends(get_current_admin)])


@router.get("", response_model=OrderPageOut)
def read_orders(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100), order_no: str | None = Query(None, max_length=32), status: OrderStatus | None = None, db: Session = Depends(get_db)):
    """1. 过滤订单号、状态、分页；2. 查询主表按下单时间倒序；3. 返回分页结果。"""
    return order_service.list_orders(db, page, limit, order_no, status)


@router.get("/{order_id}", response_model=OrderDetailOut)
def read_order(order_id: int, db: Session = Depends(get_db)):
    """1. 获取订单编号；2. 查询主从表和地址快照；3. 返回详情及商品快照。"""
    return order_service.order_detail(db, order_id)


@router.post("/{order_id}/ship", response_model=OrderOut)
def ship_order(order_id: int, db: Session = Depends(get_db)):
    """1. 获取编号；2. 行锁校验待发货，改为待收货；3. 返回最新状态。"""
    return order_service.ship_order(db, order_id)


@router.post("/{order_id}/return", response_model=OrderOut)
def return_order(order_id: int, db: Session = Depends(get_db)):
    """1. 获取编号；2. 行锁校验状态，原子退回余额并标记退款；3. 返回最新状态。"""
    return order_service.return_order(db, order_id)
