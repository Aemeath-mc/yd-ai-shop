from sqlalchemy import Boolean, Column, DateTime, Integer, String, func

from app.db.postgres import Base


class Banner(Base):
    """轮播图表。

    注意：数据库列名是 enabled，但接口/前端统一叫 is_enabled，
    这里用 Column("enabled", ...) 做映射，两边都不用改。
    """

    __tablename__ = "banner"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(100))  # 设计稿没用到，保留字段
    image_url = Column(String(255), nullable=False)
    link_url = Column(String(255))
    position = Column(String(20), nullable=False, default="home")
    sort = Column(Integer, nullable=False, default=0)
    is_enabled = Column("enabled", Boolean, nullable=False, default=True)
    create_time = Column(DateTime, nullable=False, server_default=func.now())
    update_time = Column(DateTime, nullable=False, server_default=func.now())
