from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GuideItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goods_id: int = Field(gt=0)
    spec: str = Field(default="", max_length=300)
    quantity: int = Field(default=1, ge=1, le=999)
    detail_ref: str = Field(min_length=1, max_length=64)


class GuideAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["detail", "add_to_cart", "prepare_checkout", "list_addresses", "view_cart"]
    goods_id: int | None = Field(default=None, gt=0)
    spec: str = Field(default="", max_length=300)
    quantity: int = Field(default=1, ge=1, le=999)
    detail_ref: str | None = Field(default=None, max_length=64)
    source: Literal["direct", "cart"] = "direct"
    items: list[GuideItem] = Field(default_factory=list, max_length=100)
    cart_ids: list[int] = Field(default_factory=list, max_length=100)
    address_id: int | None = Field(default=None, gt=0)
    payment_method: Literal["alipay", "balance"] = "alipay"
    draft_id: str | None = Field(default=None, max_length=64)


class GuideMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(default="", max_length=2000)
    action: GuideAction | None = None

    @model_validator(mode="after")
    def require_content(self):
        if not self.message.strip() and self.action is None:
            raise ValueError("请输入需求或选择操作")
        return self


class GuideConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)


class GuideSpeakIn(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
