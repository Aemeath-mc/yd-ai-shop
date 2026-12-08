from datetime import date, timedelta
from typing import Literal
from zoneinfo import ZoneInfo
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


DOMAINS = ("trade", "product", "customer_service")
DOMAIN_LABELS = {"trade": "交易分析", "product": "商品分析", "customer_service": "用户与服务分析"}


def today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


class AnalysisPeriod(BaseModel):
    start_date: date = Field(default_factory=lambda: today() - timedelta(days=7))
    end_date: date = Field(default_factory=lambda: today() - timedelta(days=1))

    @model_validator(mode="after")
    def validate_period(self):
        if self.start_date > self.end_date:
            raise ValueError("开始日期不能晚于结束日期")
        if (self.end_date - self.start_date).days >= 90:
            raise ValueError("单次最多分析90天")
        if self.end_date > today():
            raise ValueError("不能查询未来日期")
        return self


class AnalysisIn(AnalysisPeriod):
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value):
        if not value.strip():
            raise ValueError("请输入经营分析问题")
        return value.strip()


class SupervisorPlan(BaseModel):
    domains: list[Literal["trade", "product", "customer_service"]] = Field(min_length=1, max_length=3)
    focus: str = Field(max_length=300)


class Finding(BaseModel):
    observation: str = Field(min_length=1, max_length=400)
    evidence_ids: list[str] = Field(min_length=1, max_length=6)
    suggestion: str = Field(default="", max_length=300)


class AnalystReport(BaseModel):
    findings: list[Finding] = Field(min_length=1, max_length=4)


class SupervisorSummary(BaseModel):
    findings: list[Finding] = Field(min_length=1, max_length=4)
