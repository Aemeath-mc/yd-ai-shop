import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text

from app.db.postgres import Base


def new_id():
    return str(uuid.uuid4())


class SupportSession(Base):
    __tablename__ = "support_session"
    id = Column(String(36), primary_key=True, default=new_id)
    user_id = Column(Integer, nullable=False, index=True)
    state = Column(String(16), nullable=False, default="ai")
    assigned_admin_id = Column(Integer, index=True)
    version = Column(Integer, nullable=False, default=1)
    last_seq = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_message_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ended_at = Column(DateTime)
    __table_args__ = (
        CheckConstraint("state in ('ai','waiting','human','ended')"),
        Index("ix_support_active_user", "user_id", unique=True,
              postgresql_where=text("state != 'ended'"), sqlite_where=text("state != 'ended'")),
        Index("ix_support_queue", "state", "last_message_at"),
    )


class SupportMessage(Base):
    __tablename__ = "support_message"
    id = Column(String(36), primary_key=True, default=new_id)
    session_id = Column(String(36), ForeignKey("support_session.id"), nullable=False)
    seq = Column(Integer, nullable=False)
    sender_type = Column(String(16), nullable=False)
    sender_id = Column(Integer)
    content = Column(Text, nullable=False)
    payload = Column(JSON)
    client_message_id = Column(String(100))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("session_id", "seq"), UniqueConstraint("session_id", "sender_type", "client_message_id"))


class SupportJob(Base):
    __tablename__ = "support_ai_job"
    id = Column(String(36), primary_key=True, default=new_id)
    session_id = Column(String(36), ForeignKey("support_session.id"), nullable=False, index=True)
    message_id = Column(String(36), ForeignKey("support_message.id"), unique=True, nullable=False)
    expected_version = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default="queued", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    lease_until = Column(DateTime)
    lease_token = Column(String(36))
    error = Column(String(300))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SupportEvent(Base):
    __tablename__ = "support_event"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("support_session.id"), nullable=False, index=True)
    event_type = Column(String(40), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SupportGrant(Base):
    __tablename__ = "support_staff_grant"
    id = Column(Integer, primary_key=True)
    admin_id = Column(Integer, nullable=False, index=True)
    capability = Column(String(40), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("admin_id", "capability"),)


class SupportAudit(Base):
    __tablename__ = "support_audit_log"
    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer)
    action = Column(String(50), nullable=False)
    target_id = Column(String(64), nullable=False)
    detail = Column(JSON)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
