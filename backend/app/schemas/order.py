from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


OrderStatus = Literal["pending_payment", "pending_ship", "pending_receive", "pending_review", "completed", "cancelled", "refunding", "refunded"]


class OrderOut(BaseModel):
    id: int
    order_no: str
    amount: Decimal
    status: OrderStatus
    payment_method: str | None
    created_at: datetime


class OrderItemOut(BaseModel):
    id: int
    goods_id: int | None
    name: str
    spec: str | None
    unit_price: Decimal
    quantity: int


class OrderDetailOut(OrderOut):
    receiver_name: str | None
    address: str
    items: list[OrderItemOut] = Field(default_factory=list)


class OrderPageOut(BaseModel):
    total: int
    page: int
    limit: int
    items: list[OrderOut]
