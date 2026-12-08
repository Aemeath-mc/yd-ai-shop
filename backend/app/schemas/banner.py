from datetime import datetime

from pydantic import BaseModel, Field, field_validator


def _check_image_url(v: str) -> str:
    """图片地址只收 http(s) 或 / 开头的相对路径，挡掉 "string" 这类占位值。"""
    if v and not v.startswith(("http://", "https://", "/")):
        raise ValueError("图片 URL 需以 http://、https:// 或 / 开头")
    return v


class BannerCreateIn(BaseModel):
    """新增轮播：image_url 必填，其余有默认值。"""

    model_config = {
        "json_schema_extra": {
            "example": {
                "image_url": "/uploads/banner1.jpg",
                "link_url": "/let?sort=sales",
                "sort": 1,
                "is_enabled": True,
            }
        }
    }

    image_url: str = Field(
        min_length=1, max_length=255, description="图片 URL，必填", examples=["/uploads/banner1.jpg"]
    )
    link_url: str | None = Field(
        default=None, max_length=255, description="跳转链接", examples=["/let?sort=sales"]
    )
    sort: int = Field(default=0, ge=0, description="排序，越小越靠前", examples=[1])
    is_enabled: bool = Field(default=True, description="是否启用", examples=[True])

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str) -> str:
        return _check_image_url(v)

    @field_validator("link_url", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class BannerUpdateIn(BaseModel):
    """修改轮播：图片 URL 仍必填，sort / is_enabled 不传则保持原值。"""

    model_config = {
        "json_schema_extra": {
            "example": {
                "image_url": "/uploads/banner1.jpg",
                "link_url": "/let?category_id=2",
                "sort": 2,
                "is_enabled": True,
            }
        }
    }

    image_url: str = Field(
        min_length=1, max_length=255, description="图片 URL，必填", examples=["/uploads/banner1.jpg"]
    )
    link_url: str | None = Field(default=None, max_length=255, description="跳转链接")
    sort: int | None = Field(default=None, ge=0, description="排序，不传则不修改")
    is_enabled: bool | None = Field(default=None, description="是否启用，不传则不修改")

    @field_validator("image_url")
    @classmethod
    def check_image_url(cls, v: str) -> str:
        return _check_image_url(v)

    @field_validator("link_url", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class BannerOut(BaseModel):
    """返回给前端的轮播信息。"""

    model_config = {"from_attributes": True}

    id: int
    image_url: str
    link_url: str | None = None
    sort: int
    is_enabled: bool
    create_time: datetime


class BannerPageOut(BaseModel):
    total: int
    page: int
    limit: int
    items: list[BannerOut]
