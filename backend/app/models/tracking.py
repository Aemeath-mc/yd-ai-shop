from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Index, Integer, String

from app.db.postgres import Base


class TrackingEvent(Base):
    __tablename__ = "tracking_event"

    event_id = Column(String(64), primary_key=True)
    visitor_id = Column(String(36), nullable=False)
    session_id = Column(String(36), nullable=False)
    event_type = Column(String(32), nullable=False)
    path = Column(String(80), nullable=False)
    goods_id = Column(Integer)
    order_id = Column(Integer, unique=True)
    source = Column(String(16), nullable=False, default="browser")
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    __table_args__ = (
        Index("ix_tracking_date_type", "created_at", "event_type"),
        Index("ix_tracking_session_date", "session_id", "created_at"),
    )
