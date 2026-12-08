from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ReviewItemIn(BaseModel):
    order_item_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5, strict=True)
    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value):
        return value.strip() if isinstance(value, str) else value


class OrderReviewsIn(BaseModel):
    items: list[ReviewItemIn] = Field(min_length=1, max_length=100)


class ReviewOut(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    nickname: str
    avatar: str | None
    spec: str | None
    rating: int
    content: str
    created_at: datetime


class ReviewPageOut(BaseModel):
    items: list[ReviewOut]
    total: int
    page: int
    limit: int
