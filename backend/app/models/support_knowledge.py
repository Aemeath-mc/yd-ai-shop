from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint

from app.db.postgres import Base
from app.models.support import new_id


class SupportDocument(Base):
    __tablename__ = "support_kb_document"
    id = Column(String(36), primary_key=True, default=new_id)
    title = Column(String(200), nullable=False)
    category = Column(String(64), nullable=False, default="通用服务")
    scope_key = Column(String(128), nullable=False, default="all")
    enabled = Column(Boolean, nullable=False, default=True)
    deleted_at = Column(DateTime)
    active_version_id = Column(String(36))
    revision = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SupportVersion(Base):
    __tablename__ = "support_kb_version"
    id = Column(String(36), primary_key=True, default=new_id)
    document_id = Column(String(36), ForeignKey("support_kb_document.id"), nullable=False, index=True)
    version_no = Column(Integer, nullable=False)
    filename = Column(String(255), nullable=False)
    storage_key = Column(String(400), nullable=False)
    sha256 = Column(String(64), nullable=False)
    size = Column(Integer, nullable=False)
    source = Column(String(500), nullable=False, default="")
    original_text = Column(Text)
    valid_from = Column(DateTime)
    valid_to = Column(DateTime)
    index_status = Column(String(20), nullable=False, default="queued")
    review_status = Column(String(20), nullable=False, default="draft")
    model_fingerprint = Column(String(200))
    created_by = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("document_id", "version_no"),)


class SupportChunk(Base):
    __tablename__ = "support_kb_chunk"
    id = Column(String(64), primary_key=True)
    version_id = Column(String(36), ForeignKey("support_kb_version.id"), nullable=False, index=True)
    ordinal = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    page = Column(Integer)
    heading = Column(String(300))


class KnowledgeJob(Base):
    __tablename__ = "support_kb_job"
    id = Column(String(36), primary_key=True, default=new_id)
    version_id = Column(String(36), ForeignKey("support_kb_version.id"), nullable=False, index=True)
    job_type = Column(String(16), nullable=False, default="ingest")
    status = Column(String(20), nullable=False, default="queued", index=True)
    stage = Column(String(30), nullable=False, default="queued")
    attempts = Column(Integer, nullable=False, default=0)
    lease_until = Column(DateTime)
    lease_token = Column(String(36))
    next_run_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    error = Column(String(500))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
