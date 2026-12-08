from datetime import datetime

from fastapi import HTTPException

from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.user import AppUser
from app.service.user_service import _escape_like


STATUS = {0: "pending_payment", 1: "pending_ship", 2: "pending_receive", 3: "completed", 4: "cancelled", 5: "refunding", 6: "refunded", 7: "pending_review"}


def serialize_order(order):
    return {"id": order.id, "order_no": order.order_no, "amount": order.pay_amount,
            "status": STATUS[order.status], "payment_method": order.pay_type,
            "created_at": order.create_time}


def list_orders(db, page, limit, order_no=None, status=None):
    query = db.query(Order)
    if order_no and order_no.strip():
        query = query.filter(Order.order_no.ilike(f"%{_escape_like(order_no.strip())}%", escape="\\"))
    if status:
        query = query.filter(Order.status == next(code for code, name in STATUS.items() if name == status))
    return {"total": query.count(), "page": page, "limit": limit,
            "items": [serialize_order(order) for order in query.order_by(Order.create_time.desc(), Order.id.desc()).offset((page - 1) * limit).limit(limit).all()]}


def require_order(db, order_id, lock=False):
    query = db.query(Order).filter(Order.id == order_id)
    order = (query.with_for_update() if lock else query).first()
    if not order:
        raise HTTPException(404, "订单不存在")
    return order


def order_detail(db, order_id):
    order = require_order(db, order_id)
    items = db.query(OrderItem).filter(OrderItem.order_id == order_id).order_by(OrderItem.id).all()
    return {**serialize_order(order), "receiver_name": order.receiver_name,
            "address": "".join(part or "" for part in [order.receiver_province, order.receiver_city, order.receiver_district, order.receiver_address]),
            "items": [{"id": item.id, "goods_id": item.goods_id, "name": item.product_name,
                       "spec": item.spec, "unit_price": item.price, "quantity": item.quantity} for item in items]}


def ship_order(db, order_id):
    order = require_order(db, order_id, lock=True)
    if order.status != 1:
        raise HTTPException(400, "仅待发货订单可以发货")
    order.status = 2
    order.ship_time = order.update_time = datetime.now()
    db.commit()
    db.refresh(order)
    return serialize_order(order)


def return_order(db, order_id):
    order = require_order(db, order_id, lock=True)
    if order.status not in (1, 2):
        raise HTTPException(400, "仅待发货或待收货订单可以退款")
    if order.pay_type != "balance":
        raise HTTPException(400, "当前仅支持余额退款，其他支付方式需接入原支付渠道")
    user = db.query(AppUser).filter(AppUser.id == order.user_id).with_for_update().first()
    if not user:
        raise HTTPException(400, "订单用户不存在，无法退回余额")
    user.balance += order.pay_amount
    user.update_time = datetime.now()
    order.status = 6
    order.update_time = datetime.now()
    db.commit()
    db.refresh(order)
    return serialize_order(order)
