from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.storefront_order import AlipayPayOut, OrderCreateIn, StorefrontOrderListOut, StorefrontOrderOut
from app.schemas.review import OrderReviewsIn
from app.service.storefront_order_service import StorefrontOrderService
from app.service.tracking_service import record_success
from app.utils.user_deps import get_current_user
from app.utils.config import STOREFRONT_ORDERS_URL

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=StorefrontOrderListOut)
def read_orders(status: str | None = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).list(user.id, status)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("", response_model=StorefrontOrderOut, status_code=201)
def create_order(data: OrderCreateIn, request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        result = StorefrontOrderService(db).create(user.id, data)
        record_success(request, "order_created", order_id=result["id"])
        return result
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.get("/alipay/return")
def alipay_return(request: Request, db: Session = Depends(get_db)):
    StorefrontOrderService(db).complete_alipay(dict(request.query_params))
    return RedirectResponse(STOREFRONT_ORDERS_URL, status_code=302)


@router.get("/{order_id}", response_model=StorefrontOrderOut)
def read_order(order_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).get(user.id, order_id)
    except ValueError as error:
        raise HTTPException(404, str(error))


@router.post("/{order_id}/cancel", response_model=StorefrontOrderOut)
def cancel_order(order_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).cancel(user.id, order_id)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{order_id}/pay/balance", response_model=StorefrontOrderOut)
def pay_balance(order_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).pay_balance(user.id, order_id)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{order_id}/pay/alipay", response_model=AlipayPayOut)
def pay_alipay(order_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).pay_alipay(user.id, order_id)
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RuntimeError as error:
        raise HTTPException(503, str(error))


@router.post("/{order_id}/receive", response_model=StorefrontOrderOut, summary="确认收货，进入待评价")
def receive_order(order_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).receive(user.id, order_id)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{order_id}/reviews", response_model=StorefrontOrderOut, summary="逐商品评价，提交后完成订单")
def review_order(order_id: int, data: OrderReviewsIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return StorefrontOrderService(db).review(user.id, order_id, data)
    except ValueError as error:
        raise HTTPException(400, str(error))
