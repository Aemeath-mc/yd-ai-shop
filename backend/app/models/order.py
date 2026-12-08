from sqlalchemy import Column, DateTime, Integer, Numeric, SmallInteger, String, func

from app.db.postgres import Base


class Order(Base):
    """订单，对应数据库 orders 表。

    status 取值：0 待付款 / 1 待发货 / 2 待收货 / 3 已完成 / 4 已取消 / 5 退款中 / 6 已退款 / 7 待评价
    """

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_no = Column(String(32), unique=True, nullable=False, index=True)
    user_id = Column(Integer, index=True)  # 外键 app_user.id，删用户时置空
    total_amount = Column(Numeric(12, 2), nullable=False, default=0)
    pay_amount = Column(Numeric(12, 2), nullable=False, default=0)
    freight = Column(Numeric(10, 2), nullable=False, default=0)
    status = Column(SmallInteger, nullable=False, default=0, index=True)
    pay_type = Column(String(20))
    receiver_name = Column(String(50))
    receiver_phone = Column(String(20))
    receiver_province = Column(String(50))
    receiver_city = Column(String(50))
    receiver_district = Column(String(50))
    receiver_address = Column(String(255))
    remark = Column(String(255))
    pay_time = Column(DateTime)
    ship_time = Column(DateTime)
    finish_time = Column(DateTime)
    create_time = Column(DateTime, nullable=False, server_default=func.now())
    update_time = Column(DateTime, nullable=False, server_default=func.now())
