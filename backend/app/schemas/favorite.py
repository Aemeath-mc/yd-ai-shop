from pydantic import BaseModel, Field

from app.schemas.storefront_goods import StorefrontGoodsOut


class FavoriteIn(BaseModel):
    goods_id: int = Field(gt=0)


class FavoriteListOut(BaseModel):
    items: list[StorefrontGoodsOut]
