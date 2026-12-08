from typing import Literal

from pydantic import BaseModel, Field, field_validator


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=3000)
    client_message_id: str = Field(min_length=8, max_length=100)
    expected_version: int = Field(ge=1)

    @field_validator("content")
    @classmethod
    def clean_content(cls, value):
        if not value.strip():
            raise ValueError("消息不能为空")
        return value.strip()


class StateIn(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(default="", max_length=200)


class AssignIn(StateIn):
    admin_id: int = Field(gt=0)


class SearchIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    version_id: str | None = None
    mode: Literal["vector", "text"] = "vector"


class PublishIn(BaseModel):
    expected_revision: int = Field(ge=0)
