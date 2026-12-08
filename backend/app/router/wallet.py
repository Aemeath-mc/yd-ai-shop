from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.wallet import WalletLogOut, WalletOut, WalletRechargeIn, WalletRechargeOut
from app.service.wallet_service import WalletService
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.get("", response_model=WalletOut)
def read_wallet(user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return WalletService(db).summary(user.id)
    except ValueError as error:
        raise HTTPException(404, str(error))


@router.get("/logs", response_model=list[WalletLogOut])
def read_wallet_logs(limit: int = Query(50, ge=1, le=100), user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return WalletService(db).logs(user.id, limit)
    except ValueError as error:
        raise HTTPException(404, str(error))


@router.post("/recharge", response_model=WalletRechargeOut)
def recharge_wallet(data: WalletRechargeIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return WalletService(db).recharge(user.id, Decimal(data.amount))
    except ValueError as error:
        raise HTTPException(400, str(error))
