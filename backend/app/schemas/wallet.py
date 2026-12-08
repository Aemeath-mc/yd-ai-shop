from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class WalletRechargeIn(BaseModel):
    amount: Decimal = Field(gt=0, le=Decimal("1000000.00"), decimal_places=2)


class WalletLogOut(BaseModel):
    id: int
    type: str
    amount: Decimal
    balance_after: Decimal
    related_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class WalletOut(BaseModel):
    balance: Decimal
    logs: list[WalletLogOut]


class WalletRechargeOut(BaseModel):
    balance: Decimal
    log: WalletLogOut
