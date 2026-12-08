from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50, description="区划名称")
    parent_id: int | None = Field(default=None, description="上级区划 ID，空则为省级")
    adcode: str | None = Field(default=None, max_length=12, description="行政区划代码")
    sort: int = Field(default=0, description="排序，数值越小越靠前")
    is_enabled: bool = Field(default=True, description="启用")

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("parent_id", mode="before")
    @classmethod
    def empty_parent(cls, value: object) -> object:
        if value in ("", 0, None):
            return None
        return value

    @field_validator("adcode", mode="before")
    @classmethod
    def empty_adcode(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class RegionUpdate(RegionCreate):
    pass


class RegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
    adcode: str | None
    level: int
    sort: int
    is_enabled: bool
    created_at: datetime | None
    updated_at: datetime | None


class RegionListItem(BaseModel):
    id: int
    name: str
    level: int = Field(description="1 省 / 2 市 / 3 区")
    parent_id: int | None
    parent_name: str | None = Field(default=None, description="上级名称，省级为空")
    adcode: str | None
    sort: int
    is_enabled: bool
    children: list["RegionListItem"] = Field(default_factory=list)


class RegionListOut(BaseModel):
    items: list[RegionListItem]


class RegionTreeItem(BaseModel):
    id: int
    name: str
    parent_id: int | None
    level: int = Field(description="1 省 / 2 市 / 3 区")
    sort: int
    is_enabled: bool
    children: list["RegionTreeItem"] = Field(default_factory=list)

