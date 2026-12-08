from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.balance_log import BalanceLog
from app.models.user import AppUser


class WalletService:
    def __init__(self, db: Session):
        self.db = db

    def summary(self, user_id: int):
        user = self._user(user_id)
        logs = (self.db.query(BalanceLog)
                .filter(BalanceLog.user_id == user_id)
                .order_by(BalanceLog.created_at.desc(), BalanceLog.id.desc())
                .limit(100).all())
        return {"balance": user.balance or Decimal("0.00"), "logs": logs}

    def logs(self, user_id: int, limit: int = 50):
        self._user(user_id)
        return (self.db.query(BalanceLog)
                .filter(BalanceLog.user_id == user_id)
                .order_by(BalanceLog.created_at.desc(), BalanceLog.id.desc())
                .limit(limit).all())

    def recharge(self, user_id: int, amount: Decimal):
        user = self.db.query(AppUser).filter(AppUser.id == user_id).populate_existing().with_for_update().first()
        if not user or not user.enabled:
            raise ValueError("用户不存在")
        amount = Decimal(amount).quantize(Decimal("0.01"))
        if amount <= 0:
            raise ValueError("充值金额必须大于 0")
        balance_after = (user.balance or Decimal("0.00")) + amount
        if balance_after > Decimal("9999999999.99"):
            raise ValueError("账户余额已达上限")
        user.balance = balance_after
        log = BalanceLog(user_id=user_id, type="recharge", amount=amount,
                         balance_after=user.balance)
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        return {"balance": user.balance, "log": log}

    def _user(self, user_id: int):
        user = self.db.query(AppUser).filter(AppUser.id == user_id, AppUser.enabled.is_(True)).first()
        if not user:
            raise ValueError("用户不存在")
        return user
