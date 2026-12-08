from sqlalchemy import Boolean, Column, DateTime, Integer, Numeric, String, func

from app.db.postgres import Base


class AppUser(Base):
    """前台用户，对应数据库 app_user 表。"""

    __tablename__ = "app_user"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password = Column(String(255), nullable=False)  # bcrypt 哈希
    nickname = Column(String(50))
    phone = Column(String(20), index=True)
    avatar = Column(String(255))
    balance = Column(Numeric(12, 2), nullable=False, default=0)
    enabled = Column(Boolean, nullable=False, default=True)
    last_login_time = Column(DateTime)
    create_time = Column(DateTime, nullable=False, server_default=func.now())
    update_time = Column(DateTime, nullable=False, server_default=func.now())
