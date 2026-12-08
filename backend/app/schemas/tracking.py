import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def clean_path(value):
    value = value.split("?", 1)[0].split("#", 1)[0]
    if re.fullmatch(r"/goods/[1-9][0-9]*", value):
        return "/goods/:id"
    if re.fullmatch(r"/(?:user/)?orders/[1-9][0-9]*", value):
        return "/user/orders/:id"
    if value in {"/", "/goods", "/goods/:id", "/user/orders/:id", "/cart", "/checkout", "/assistant", "/login", "/register",
                 "/user/addresses", "/user/orders", "/user/wallet", "/user/favorites", "/user/profile"}:
        return value
    return "/other"


class TrackingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    visitor_id: UUID
    session_id: UUID
    event_type: Literal["page_view", "goods_impression", "goods_click", "goods_view", "checkout_view"]
    path: str = Field(max_length=500)
    goods_id: int | None = Field(default=None, gt=0, le=2147483647)

    @field_validator("path")
    @classmethod
    def normalize_path(cls, value):
        return clean_path(value)

    @model_validator(mode="after")
    def validate_goods(self):
        if self.event_type.startswith("goods_") and self.goods_id is None:
            raise ValueError("商品事件必须包含商品ID")
        if self.event_type == "checkout_view" and self.path not in {"/checkout", "/assistant"}:
            raise ValueError("结算事件页面无效")
        return self


class TrackingBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[TrackingIn] = Field(min_length=1, max_length=40)
