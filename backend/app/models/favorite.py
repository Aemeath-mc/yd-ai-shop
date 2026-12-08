from sqlalchemy import Column, DateTime, ForeignKey, Integer, UniqueConstraint, func

from app.db.postgres import Base


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "goods_id", name="uq_favorites_user_goods"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_user.id"), nullable=False, index=True)
    goods_id = Column(Integer, ForeignKey("goods.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
