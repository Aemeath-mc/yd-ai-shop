from datetime import date as DateValue
from decimal import Decimal

from pydantic import BaseModel, Field


class SalesDayOut(BaseModel):
    date: DateValue = Field(description="日期 YYYY-MM-DD")
    amount: Decimal = Field(description="当日销售额")


class DashboardOut(BaseModel):
    today_gmv: Decimal = Field(description="今日 GMV")
    total_gmv: Decimal = Field(description="累计 GMV")
    today_orders: int = Field(description="今日订单数")
    total_orders: int = Field(description="累计订单数")
    user_count: int = Field(description="用户数")
    pending_ship_orders: int = Field(description="待发货订单数")
    sales_last_7_days: list[SalesDayOut] = Field(description="近 7 日销售额")

