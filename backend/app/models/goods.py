from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    func,
    text,
)

from app.db.postgres import Base


class Goods(Base):
    """商品（单表：基础信息 + 规格/SKU JSON）"""

    __tablename__ = "goods"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True, comment="名称")
    subtitle = Column(String(200), nullable=True, comment="副标题")
    category_id = Column(
        Integer,
        ForeignKey("categories.id"),
        nullable=False,
        index=True,
        comment="二级分类 ID",
    )
    cover_url = Column(String(255), nullable=True, comment="封面图 URL")
    gallery_urls = Column(
        JSON,
        nullable=True,
        comment="图集 URL 列表，如 [\"https://...\", \"https://...\"]",
    )
    detail_html = Column(Text, nullable=True, comment="详情 HTML")
    specs = Column(
        JSON,
        nullable=True,
        comment='规格定义，如 [{"name": "颜色", "values": ["红", "绿"]}]',
    )
    skus = Column(
        JSON,
        nullable=True,
        comment='SKU 列表，如 [{"spec": "颜色:红 / 尺码:S", "price": 899, "original_price": 1299, "stock": 50}]',
    )
    min_price = Column(
        Numeric(10, 2),
        nullable=True,
        comment="最低价（列表展示，取各 SKU 售价最小值）",
    )
    sales = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="销量",
    )
    is_on_shelf = Column(
        Boolean,
        nullable=False,
        server_default=text("true"),
        comment="上架",
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

