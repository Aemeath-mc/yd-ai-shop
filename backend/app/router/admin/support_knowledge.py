import re
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.support_knowledge import KnowledgeJob, SupportChunk, SupportDocument, SupportVersion
from app.models.support import SupportAudit
from app.schemas.support import PublishIn, SearchIn
from app.service import support_ingestion_service as ingestion
from app.service.support_permissions import require
from app.service.support_rag_service import search

router = APIRouter(prefix="/admin/support/knowledge", tags=["admin/support/knowledge"])


def date_value(value):
    if not value:
        return None
    try:
        from datetime import timezone
        from zoneinfo import ZoneInfo
        parsed = datetime.fromisoformat(value)
        return parsed.replace(tzinfo=ZoneInfo("Asia/Shanghai")).astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo is None else parsed.astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        raise HTTPException(422, "有效期格式不正确")


async def read_upload(file):
    from app.utils.support_config import MAX_UPLOAD
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(422, "文件超过上传大小限制")
    return content


def version_out(db, version):
    document = db.get(SupportDocument, version.document_id)
    job = db.query(KnowledgeJob).filter_by(version_id=version.id).order_by(KnowledgeJob.created_at.desc()).first()
    return {"id": version.id, "document_id": version.document_id, "title": document.title if document else "", "version_no": version.version_no,
            "filename": version.filename, "size": version.size, "index_status": version.index_status, "review_status": version.review_status,
            "model_fingerprint": version.model_fingerprint, "created_at": version.created_at.isoformat(), "job": {
                "id": job.id, "status": job.status, "stage": job.stage, "attempts": job.attempts, "error": job.error} if job else None}


@router.get("/documents/{document_id}")
def document_detail(document_id: str, admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    document = db.get(SupportDocument, document_id)
    if not document or document.deleted_at:
        raise HTTPException(404, "知识文档不存在")
    return {"id": document.id, "title": document.title, "category": document.category, "scope_key": document.scope_key,
            "revision": document.revision, "enabled": document.enabled, "active_version_id": document.active_version_id,
            "versions": [version_out(db, version) for version in db.query(SupportVersion).filter_by(document_id=document.id).order_by(SupportVersion.version_no.desc())]}


@router.get("/documents")
def documents(admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    rows = db.query(SupportDocument).filter(SupportDocument.deleted_at.is_(None)).order_by(SupportDocument.created_at.desc()).all()
    return {"items": [{"id": row.id, "title": row.title, "category": row.category, "scope_key": row.scope_key, "enabled": row.enabled,
                       "revision": row.revision, "active_version_id": row.active_version_id,
                       "versions": [version_out(db, version) for version in db.query(SupportVersion).filter_by(document_id=row.id).order_by(SupportVersion.version_no.desc()).all()]}
                      for row in rows]}


@router.post("/documents", status_code=201)
async def upload(file: UploadFile = File(...), title: str = Form(..., min_length=1, max_length=200), category: str = Form("通用服务", max_length=64), scope_key: str = Form("all", max_length=128), source: str = Form("", max_length=500),
                 valid_from: str = Form(""), valid_to: str = Form(""),
                 admin=Depends(require("support.kb.manage")), db: Session = Depends(get_db)):
    content = await read_upload(file)
    if not title.strip():
        raise HTTPException(422, "标题不能为空")
    return ingestion.upload(db, file.filename or "source.txt", content, title.strip(), category, scope_key, source, admin.id,
                            valid_from=date_value(valid_from), valid_to=date_value(valid_to))


@router.post("/documents/{document_id}/versions", status_code=201)
async def new_version(document_id: str, file: UploadFile = File(...), source: str = Form("", max_length=500), valid_from: str = Form(""), valid_to: str = Form(""), admin=Depends(require("support.kb.manage")), db: Session = Depends(get_db)):
    return ingestion.upload(db, file.filename or "source.txt", await read_upload(file), "", "通用服务", "all", source, admin.id, document_id=document_id,
                            valid_from=date_value(valid_from), valid_to=date_value(valid_to))


@router.get("/versions/{version_id}/chunks")
def chunks(version_id: str, admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    version = db.get(SupportVersion, version_id)
    if not version:
        raise HTTPException(404, "版本不存在")
    return {"version": version_out(db, version), "items": [{"id": row.id, "ordinal": row.ordinal, "page": row.page, "content": row.content}
                                                            for row in db.query(SupportChunk).filter_by(version_id=version_id).order_by(SupportChunk.ordinal)]}


@router.post("/search-test")
def search_test(data: SearchIn, admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    try:
        if data.mode == "text":
            return {"mode": "text", "items": preview_text(db, data.question, data.version_id)}
        return {"mode": "vector", "items": search(db, data.question, data.version_id)}
    except RuntimeError as error:
        raise HTTPException(503, str(error))
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception:
        raise HTTPException(503, "知识检索服务不可用，请检查Milvus或向量服务")


def preview_text(db, question, version_id):
    version = db.get(SupportVersion, version_id) if version_id else None
    document = db.get(SupportDocument, version.document_id) if version else None
    if not document or document.deleted_at:
        raise ValueError("原文查找仅限所选文档版本")
    words = []
    for token in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", question.casefold()):
        if token.isascii() or len(token) == 1:
            words.append(token)
        else:
            words.extend(token[index:index + 2] for index in range(len(token) - 1))
    words = list(dict.fromkeys(words))[:64]
    matches = []
    for chunk in db.query(SupportChunk).filter_by(version_id=version.id).order_by(SupportChunk.ordinal):
        content = chunk.content.casefold()
        found = [word for word in words if word in content]
        if found:
            matches.append({"chunk_id": chunk.id, "version_id": version.id, "title": document.title,
                            "version": version.version_no, "content": chunk.content, "matched_terms": found})
    return sorted(matches, key=lambda item: -len(item["matched_terms"]))[:5]


@router.post("/versions/{version_id}/publish")
def publish(version_id: str, data: PublishIn, admin=Depends(require("support.kb.publish")), db: Session = Depends(get_db)):
    return ingestion.publish(db, version_id, data.expected_revision, admin.id)


@router.post("/documents/{document_id}/disable")
def disable(document_id: str, admin=Depends(require("support.kb.publish")), db: Session = Depends(get_db)):
    document = db.query(SupportDocument).filter_by(id=document_id).with_for_update().first()
    if not document or document.deleted_at:
        raise HTTPException(404, "知识文档不存在")
    document.enabled = False
    document.revision += 1
    db.add(SupportAudit(actor_id=admin.id, action="knowledge.disable", target_id=document.id))
    db.commit()
    return {"enabled": False, "revision": document.revision}


@router.get("/jobs")
def jobs(admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    return {"items": [{"id": job.id, "version_id": job.version_id, "status": job.status, "stage": job.stage, "attempts": job.attempts, "error": job.error}
                      for job in db.query(KnowledgeJob).order_by(KnowledgeJob.created_at.desc()).limit(100)]}


@router.get("/versions/{version_id}/file")
def download(version_id: str, admin=Depends(require("support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    version = db.get(SupportVersion, version_id)
    document = db.get(SupportDocument, version.document_id) if version else None
    if not document or document.deleted_at:
        raise HTTPException(404, "原文不存在")
    path = ingestion.safe_path(version.storage_key)
    if not path.is_file():
        raise HTTPException(404, "原文件不可用，请检查离线存储")
    return FileResponse(path, filename=version.filename, media_type="application/octet-stream")


@router.post("/jobs/{job_id}/retry")
def retry(job_id: str, admin=Depends(require("support.kb.manage")), db: Session = Depends(get_db)):
    job = db.query(KnowledgeJob).filter_by(id=job_id).with_for_update().first()
    if not job or job.status != "failed":
        raise HTTPException(409, "只有失败任务可以重试")
    document = db.get(SupportDocument, db.get(SupportVersion, job.version_id).document_id)
    if document.deleted_at:
        raise HTTPException(409, "文档已删除")
    job.status, job.error, job.attempts, job.next_run_at = "queued", None, 0, datetime.utcnow()
    db.add(SupportAudit(actor_id=admin.id, action="knowledge.retry", target_id=job.id))
    db.commit()
    return {"queued": True}


@router.post("/versions/{version_id}/reindex")
def reindex(version_id: str, admin=Depends(require("support.kb.manage")), db: Session = Depends(get_db)):
    version = db.query(SupportVersion).filter_by(id=version_id).with_for_update().first()
    document = db.get(SupportDocument, version.document_id) if version else None
    if not document or document.deleted_at:
        raise HTTPException(404, "文档不存在")
    if version.review_status == "published":
        raise HTTPException(409, "已发布版本请上传新版本后重建，以保留当前线上索引")
    if not db.query(KnowledgeJob).filter(KnowledgeJob.version_id == version_id, KnowledgeJob.status.in_(["queued", "running"])).first():
        db.add(KnowledgeJob(version_id=version_id))
        version.index_status = "queued"
    db.commit()
    return {"queued": True}


@router.delete("/documents/{document_id}")
def delete(document_id: str, admin=Depends(require("support.kb.publish")), db: Session = Depends(get_db)):
    document = db.query(SupportDocument).filter_by(id=document_id).with_for_update().first()
    if not document:
        raise HTTPException(404, "文档不存在")
    if not document.deleted_at:
        document.deleted_at, document.enabled = datetime.utcnow(), False
        document.revision += 1
        for version in db.query(SupportVersion).filter_by(document_id=document.id):
            db.add(KnowledgeJob(version_id=version.id, job_type="cleanup", next_run_at=datetime.utcnow()))
        db.add(SupportAudit(actor_id=admin.id, action="knowledge.delete", target_id=document.id))
        db.commit()
    return {"deleted": True}
