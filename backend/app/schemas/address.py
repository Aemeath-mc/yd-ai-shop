import re

from pydantic import BaseModel, Field, field_validator


class AddressIn(BaseModel):
    receiver_name: str = Field(min_length=1, max_length=50)
    phone: str = Field(pattern=r"^1[3-9]\d{9}$")
    province_id: int = Field(gt=0)
    city_id: int = Field(gt=0)
    district_id: int | None = Field(default=None, gt=0)
    detail: str = Field(min_length=1, max_length=255)
    is_default: bool = False

    @field_validator("receiver_name", "detail", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class AddressOut(AddressIn):
    id: int
    province_name: str
    city_name: str
    district_name: str | None
    full_address: str

