from sqlalchemy import Boolean, Column, DateTime, Integer, String, func

from app.db.postgres import Base


class Admin(Base):
    """后台管理员，对应数据库 admin 表。"""

    __tablename__ = "admin"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password = Column(String(255), nullable=False)  # bcrypt 哈希，不存明文
    nickname = Column(String(50))
    avatar = Column(String(255))
    enabled = Column(Boolean, nullable=False, default=True)
    last_login_time = Column(DateTime)
    create_time = Column(DateTime, nullable=False, server_default=func.now())
    update_time = Column(DateTime, nullable=False, server_default=func.now())
