from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, RootModel

from app.schemas.category import FilterAttr


class StorefrontGoodsFilters(RootModel[dict[str, str]]):
    pass


class StorefrontGoodsOut(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    name: str
    subtitle: str | None
    category_id: int
    cover_url: str | None
    min_price: Decimal | None
    sales: int
    created_at: datetime | None
    matching_specs: list[str] = Field(default_factory=list)


class StorefrontGoodsDetailOut(StorefrontGoodsOut):
    gallery_urls: list[str] | None
    detail_html: str | None
    specs: list[FilterAttr] | None
    skus: list[dict]


class StorefrontGoodsPageOut(BaseModel):
    total: int
    page: int
    limit: int
    filter_attrs: list[FilterAttr] = Field(default_factory=list)
    items: list[StorefrontGoodsOut]
