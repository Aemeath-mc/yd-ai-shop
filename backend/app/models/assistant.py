from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, String, Text

from app.db.postgres import Base


class AssistantSession(Base):
    __tablename__ = "assistant_sessions"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, index=True)
    anonymous_hash = Column(String(64), nullable=False)
    state = Column(JSON, nullable=False, default=dict)
    running_request = Column(String(64))
    busy_until = Column(DateTime)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False, index=True)


class AssistantOperation(Base):
    __tablename__ = "assistant_operations"

    id = Column(String(128), primary_key=True)
    session_id = Column(String(64), nullable=False, index=True)
    user_id = Column(Integer, index=True)
    result = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AssistantCheckoutDraft(Base):
    __tablename__ = "assistant_checkout_drafts"

    id = Column(String(64), primary_key=True)
    session_id = Column(String(64), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    status = Column(String(20), nullable=False, default="ready")
    snapshot = Column(JSON, nullable=False)
    order_id = Column(Integer, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AssistantKnowledge(Base):
    __tablename__ = "assistant_knowledge"

    id = Column(String(64), primary_key=True)
    title = Column(String(200), nullable=False)
    source = Column(String(500), nullable=False)
    goods_id = Column(Integer, index=True)
    content = Column(Text, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
