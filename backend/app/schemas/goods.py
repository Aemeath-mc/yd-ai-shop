from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.category import FilterAttr


class GoodsSku(BaseModel):
    spec: str = Field(default="", max_length=300)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    original_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    stock: int = Field(default=0, ge=0)


class GoodsCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category_id: int = Field(gt=0)
    subtitle: str | None = Field(default=None, max_length=200)
    cover_url: str | None = Field(default=None, max_length=255)
    gallery_urls: list[str] | None = Field(default=None, max_length=9)
    detail_html: str | None = Field(default=None, max_length=100000, description="Markdown 商品详情")
    specs: list[FilterAttr] | None = Field(default=None, max_length=5)
    skus: list[GoodsSku] = Field(min_length=1, max_length=200)
    is_on_shelf: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("cover_url")
    @classmethod
    def check_cover(cls, value):
        if value and not value.startswith(("http://", "https://", "/")):
            raise ValueError("封面 URL 格式不正确")
        return value or None

    @field_validator("gallery_urls")
    @classmethod
    def check_gallery(cls, value):
        if any(not url.startswith(("http://", "https://", "/")) or len(url) > 255 for url in value or []):
            raise ValueError("图集 URL 格式不正确")
        return value

    model_config = {"json_schema_extra": {"example": {"name": "云东无线鼠标", "category_id": 2, "specs": [{"name": "颜色", "values": ["白"]}], "skus": [{"spec": "颜色:白", "price": 99, "original_price": 129, "stock": 50}], "is_on_shelf": True}}}


class GoodsUpdateIn(GoodsCreateIn):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category_id: int | None = Field(default=None, gt=0)
    skus: list[GoodsSku] | None = Field(default=None, min_length=1, max_length=200)
    is_on_shelf: bool | None = None

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for name in ("name", "category_id", "skus", "is_on_shelf"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} 不能为 null")
        return self


class GoodsOut(GoodsCreateIn):
    model_config = {"from_attributes": True}
    id: int
    min_price: Decimal | None
    sales: int
    created_at: datetime | None
    updated_at: datetime | None


class GoodsPageOut(BaseModel):
    total: int
    page: int
    limit: int
    items: list[GoodsOut]
