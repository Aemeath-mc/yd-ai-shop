from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, func

from app.db.postgres import Base


class BalanceLog(Base):
    __tablename__ = "balance_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_user.id"), nullable=False, index=True)
    type = Column(String(20), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    balance_after = Column(Numeric(12, 2), nullable=False)
    related_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
