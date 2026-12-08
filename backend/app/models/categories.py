from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, func, text

from app.db.postgres import Base


class Category(Base):
    """商品分类（一级 / 二级；二级可配筛选属性）"""

    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False, index=True, comment="分类名称")
    parent_id = Column(
        Integer,
        ForeignKey("categories.id"),
        nullable=True,
        index=True,
        comment="上级分类 ID，空则为一级分类",
    )
    image_url = Column(String(255), nullable=True, comment="分类图片 URL")
    filter_attrs = Column(
        JSON,
        nullable=True,
        comment='二级筛选属性，如 [{"name": "颜色", "values": ["红", "蓝"]}]',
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
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

