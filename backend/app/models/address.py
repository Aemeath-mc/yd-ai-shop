from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func, text

from app.db.postgres import Base


class Address(Base):
    __tablename__ = "addresses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_user.id"), nullable=False, index=True)
    receiver_name = Column(String(50), nullable=False)
    phone = Column(String(20), nullable=False)
    province_id = Column(Integer, ForeignKey("regions.id"), nullable=False)
    city_id = Column(Integer, ForeignKey("regions.id"), nullable=False)
    district_id = Column(Integer, ForeignKey("regions.id"), nullable=True)
    detail = Column(String(255), nullable=False)
    is_default = Column(Boolean, nullable=False, server_default=text("false"))
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
