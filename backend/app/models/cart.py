from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, text

from app.db.postgres import Base


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (UniqueConstraint("user_id", "goods_id", "spec", name="uq_cart_user_goods_spec"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_user.id"), nullable=False, index=True)
    goods_id = Column(Integer, ForeignKey("goods.id"), nullable=False, index=True)
    spec = Column(String(300), nullable=False, server_default=text("''"))
    quantity = Column(Integer, nullable=False, server_default=text("1"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
