from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func, text

from app.db.postgres import Base


class Region(Base):
    """省市区（最多三级：省 / 市 / 区）"""

    __tablename__ = "regions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False, index=True, comment="区划名称")
    parent_id = Column(
        Integer,
        ForeignKey("regions.id"),
        nullable=True,
        index=True,
        comment="上级区划 ID，空则为省级",
    )
    adcode = Column(
        String(12),
        unique=True,
        nullable=True,
        index=True,
        comment="行政区划代码",
    )
    level = Column(
        Integer,
        nullable=False,
        index=True,
        comment="层级：1 省 / 2 市 / 3 区",
    )
    sort = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="排序，数值越小越靠前",
    )
    is_enabled = Column(
        Boolean,
        nullable=False,
        server_default=text("true"),
        comment="启用",
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

