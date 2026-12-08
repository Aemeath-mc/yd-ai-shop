from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class OrderCreateIn(BaseModel):
    address_id: int = Field(gt=0)
    cart_ids: list[int] = Field(default_factory=list, max_length=100)
    payment_method: Literal["balance", "alipay"] = "balance"


class StorefrontOrderItemOut(BaseModel):
    id: int
    goods_id: int | None
    name: str
    cover_url: str | None
    spec: str | None
    unit_price: Decimal
    quantity: int


class StorefrontOrderOut(BaseModel):
    id: int
    order_no: str
    amount: Decimal
    status: str
    payment_method: str | None
    receiver_name: str | None
    receiver_phone: str | None = None
    paid_at: datetime | None = None
    shipped_at: datetime | None = None
    received_at: datetime | None = None
    address: str
    created_at: datetime | None
    items: list[StorefrontOrderItemOut] = Field(default_factory=list)


class StorefrontOrderListOut(BaseModel):
    items: list[StorefrontOrderOut]


class AlipayPayOut(BaseModel):
    pay_url: str
