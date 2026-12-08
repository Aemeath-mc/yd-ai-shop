from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class UserRegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=72)
    nickname: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, pattern=r"^1[3-9]\d{9}$")

    @field_validator("username", "nickname", "phone", mode="before")
    @classmethod
    def strip_optional(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class UserLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=72)


class UserOut(BaseModel):
    id: int
    username: str
    nickname: str | None
    phone: str | None
    avatar: str | None
    balance: float
    enabled: bool
    create_time: datetime

    model_config = {"from_attributes": True}


class UserAuthOut(BaseModel):
    token: str
    token_type: str = "Bearer"
    user: UserOut
