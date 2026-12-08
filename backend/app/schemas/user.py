from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class UserCreateIn(BaseModel):
    """新增用户入参（对应设计稿「新增用户」弹窗）。

    必填：登录账号、密码；其余选填，前端留空时传空字符串也会被转成 None。
    """

    # Swagger 的 Try it out 会用这个 example 预填请求体，
    # 不写的话每个字段都是 "string"，一执行就被 phone/avatar 的校验打回 422
    model_config = {
        "json_schema_extra": {
            "example": {
                "username": "testuser",
                "password": "123456",
                "nickname": "测试用户",
                "phone": "13800138000",
                "avatar": "/avatars/demo.jpg",
                "enabled": True,
            }
        }
    }

    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[A-Za-z0-9_]+$",
        description="登录账号，字母数字下划线",
        examples=["testuser"],
    )
    password: str = Field(
        min_length=6, max_length=72, description="密码，6-72 位", examples=["123456"]
    )
    nickname: str | None = Field(
        default=None, max_length=50, description="昵称，前台展示用", examples=["测试用户"]
    )
    phone: str | None = Field(
        default=None, pattern=r"^1[3-9]\d{9}$", description="手机号", examples=["13800138000"]
    )
    avatar: str | None = Field(
        default=None,
        max_length=255,
        description="头像 URL 或路径，需 http://、https:// 或 / 开头",
        examples=["/avatars/demo.jpg"],
    )
    enabled: bool = Field(default=True, description="是否启用", examples=[True])

    @field_validator("username", mode="before")
    @classmethod
    def strip_username(cls, v):
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("nickname", "phone", "avatar", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        """前端没填的字段常传 ""，统一转 None，避免触发格式校验。"""
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("avatar")
    @classmethod
    def check_avatar(cls, v):
        if v and not v.startswith(("http://", "https://", "/")):
            raise ValueError("头像需以 http://、https:// 或 / 开头")
        return v


class UserUpdateIn(BaseModel):
    """修改用户入参：全部选填，只更新传了的字段。

    与新增的区别：
      - password 不传或传 "" 表示不改密码，传了才重新哈希
      - username / phone 传了要做「排除自己」的查重
      - nickname / phone / avatar 显式传 null 表示清空该项
    """

    model_config = {
        "json_schema_extra": {
            "example": {
                "nickname": "新昵称",
                "phone": "13900139000",
                "avatar": "/avatars/demo.jpg",
                "enabled": True,
            }
        }
    }

    username: str | None = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[A-Za-z0-9_]+$",
        description="登录账号，不传则不修改",
    )
    password: str | None = Field(
        default=None, min_length=6, max_length=72, description="密码，不传或传空表示不修改"
    )
    nickname: str | None = Field(default=None, max_length=50, description="昵称，传 null 清空")
    phone: str | None = Field(default=None, pattern=r"^1[3-9]\d{9}$", description="手机号")
    avatar: str | None = Field(default=None, max_length=255, description="头像，传 null 清空")
    enabled: bool | None = Field(default=None, description="是否启用")

    @field_validator("username", "password", "nickname", "phone", "avatar", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        """空字符串一律当没传，前端表单留空就是这个值。"""
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("avatar")
    @classmethod
    def check_avatar(cls, v):
        if v and not v.startswith(("http://", "https://", "/")):
            raise ValueError("头像需以 http://、https:// 或 / 开头")
        return v


class UserOut(BaseModel):
    """返回给前端的用户信息，注意不带 password。"""

    model_config = {"from_attributes": True}

    id: int
    username: str
    nickname: str | None = None
    phone: str | None = None
    avatar: str | None = None
    balance: float
    enabled: bool
    create_time: datetime


class UserPageOut(BaseModel):
    """分页结果：total 是满足搜索条件的总条数，前端据此算总页数。"""

    total: int
    page: int
    limit: int
    items: list[UserOut]
