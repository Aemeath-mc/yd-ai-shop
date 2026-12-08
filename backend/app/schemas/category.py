from pydantic import BaseModel, Field, field_validator


class FilterAttr(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    values: list[str] = Field(min_length=1, max_length=30)

    @field_validator("values", mode="before")
    @classmethod
    def parse_values(cls, value):
        if isinstance(value, str):
            value = value.replace("，", ",").split(",")
        if not isinstance(value, list):
            raise ValueError("可选值必须是列表或逗号分隔的文本")
        return list(dict.fromkeys(str(item).strip() for item in value if str(item).strip()))

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class CategoryCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    parent_id: int | None = Field(default=None, gt=0)
    image_url: str | None = Field(default=None, max_length=255)
    filter_attrs: list[FilterAttr] | None = None
    sort: int = Field(default=0, ge=0)
    is_enabled: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("image_url")
    @classmethod
    def check_image(cls, value):
        if value and not value.startswith(("http://", "https://", "/")):
            raise ValueError("图片 URL 需以 http(s):// 或 / 开头")
        return value or None

    model_config = {"json_schema_extra": {"example": {"name": "数码配件", "parent_id": None, "sort": 1, "is_enabled": True}}}


class CategoryUpdateIn(CategoryCreateIn):
    pass


class CategoryOut(CategoryCreateIn):
    model_config = {"from_attributes": True}
    id: int


class CategoryTreeOut(CategoryOut):
    level: int
    parent_name: str | None = None
    children: list["CategoryTreeOut"] = Field(default_factory=list)


class CategoryListOut(BaseModel):
    items: list[CategoryTreeOut]
