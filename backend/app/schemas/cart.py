from decimal import Decimal

from pydantic import BaseModel, Field


class CartCreateIn(BaseModel):
    goods_id: int = Field(gt=0)
    spec: str = Field(default="", max_length=300)
    quantity: int = Field(default=1, ge=1, le=999)


class CartUpdateIn(BaseModel):
    quantity: int = Field(ge=1, le=999)


class CartItemOut(BaseModel):
    id: int
    goods_id: int
    name: str
    cover_url: str | None
    spec: str
    price: Decimal
    original_price: Decimal | None
    quantity: int
    stock: int


class CartListOut(BaseModel):
    items: list[CartItemOut]
    count: int
    amount: Decimal
