from pydantic import BaseModel, Field


class AdminLoginIn(BaseModel):
    """登录入参：用户名至少 4 个字符、密码至少 6 个字符。"""

    username: str = Field(min_length=4, max_length=50, examples=["admin"])
    password: str = Field(min_length=6, max_length=72, examples=["admin123"])


class AdminInfo(BaseModel):
    id: int
    username: str
    nickname: str | None = None
    avatar: str | None = None


class AdminLoginOut(BaseModel):
    """登录出参：JWT 放在 token 里，前端后续请求带 Authorization: Bearer <token>。"""

    token: str
    token_type: str = "Bearer"
    expires_in: int = Field(description="有效期，单位秒")
    admin: AdminInfo
