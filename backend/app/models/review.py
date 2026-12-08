from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint, func

from app.db.postgres import Base


class GoodsReview(Base):
    __tablename__ = "goods_reviews"
    __table_args__ = (UniqueConstraint("order_item_id", name="uq_goods_review_order_item"),)

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, nullable=False, index=True)
    order_item_id = Column(Integer, nullable=False)
    goods_id = Column(Integer, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    nickname = Column(String(50), nullable=False)
    avatar = Column(String(255))
    spec = Column(String(300))
    rating = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
