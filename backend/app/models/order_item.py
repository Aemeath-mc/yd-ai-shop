from sqlalchemy import Column, DateTime, Integer, Numeric, String, func

from app.db.postgres import Base


class OrderItem(Base):
    __tablename__ = "order_item"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, nullable=False, index=True)
    product_id = Column(Integer)
    goods_id = Column(Integer, index=True)
    product_name = Column(String(100), nullable=False)
    product_cover = Column(String(255))
    spec = Column(String(300))
    price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    subtotal = Column(Numeric(12, 2), nullable=False)
    create_time = Column(DateTime, server_default=func.now())
