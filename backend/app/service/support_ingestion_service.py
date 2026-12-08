import hashlib
import json
import os
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import HTTPException

from app.models.support import SupportAudit, new_id
from app.models.support_knowledge import KnowledgeJob, SupportChunk, SupportDocument, SupportVersion
from app.service import support_rag_service as rag
from app.utils import support_config as config


ALLOWED = {".txt", ".md", ".pdf", ".docx"}


def safe_path(key):
    path = (config.UPLOAD_DIR / key).resolve()
    if not path.is_relative_to(config.UPLOAD_DIR):
        raise ValueError("非法存储路径")
    return path


def upload(db, filename, content, title, category, scope_key, source, admin_id, document_id=None, valid_from=None, valid_to=None):
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED or len(content) > config.MAX_UPLOAD or not content:
        raise HTTPException(422, "仅支持20MB以内的TXT、Markdown、文字PDF和DOCX")
    if suffix == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(422, "PDF文件签名无效")
    if suffix == ".docx":
        import io
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist() or sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
                    raise ValueError()
                if any("vbaProject" in name for name in archive.namelist()):
                    raise ValueError()
        except (ValueError, zipfile.BadZipFile):
            raise HTTPException(422, "DOCX格式无效、含宏或解压大小超限")
    if suffix in {".txt", ".md"}:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(422, "文本文件请使用UTF-8编码")
    if valid_from and valid_to and valid_to <= valid_from:
        raise HTTPException(422, "有效期结束时间必须晚于开始时间")
    if scope_key != "all" and not re.fullmatch(r"(?:goods|category):[1-9]\d*", scope_key):
        raise HTTPException(422, "适用范围应为all、goods:商品ID或category:分类ID")
    if document_id:
        document = db.query(SupportDocument).filter_by(id=document_id).with_for_update().first()
        if not document or document.deleted_at:
            raise HTTPException(404, "知识文档不存在")
        version_no = db.query(SupportVersion).filter_by(document_id=document.id).count() + 1
    else:
        document = SupportDocument(title=title, category=category, scope_key=scope_key)
        db.add(document)
        db.flush()
        version_no = 1
    version_id = new_id()
    key = f"{document.id}/{version_id}/source{suffix}"
    path = safe_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".pending")
    try:
        with temporary.open("wb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(path)
        version = SupportVersion(id=version_id, document_id=document.id, version_no=version_no,
                                 filename=Path(filename).name[:255], storage_key=key, sha256=hashlib.sha256(content).hexdigest(),
                                 size=len(content), source=source, created_by=admin_id, valid_from=valid_from, valid_to=valid_to)
        db.add(version)
        db.flush()
        job = KnowledgeJob(version_id=version.id)
        db.add(job)
        db.add(SupportAudit(actor_id=admin_id, action="knowledge.upload", target_id=document.id, detail={"version_id": version.id}))
        db.commit()
        return {"document_id": document.id, "version_id": version.id, "job_id": job.id}
    except Exception:
        db.rollback()
        temporary.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        raise


def parse_file(version):
    path = safe_path(version.storage_key)
    if hashlib.sha256(path.read_bytes()).hexdigest() != version.sha256:
        raise ValueError("文件校验失败，请重新上传")
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        pages = [(None, path.read_text(encoding="utf-8-sig"))]
    elif suffix == ".docx":
        from docx import Document
        document = Document(path)
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        paragraphs.extend(" | ".join(cell.text for cell in row.cells) for table in document.tables for row in table.rows)
        pages = [(None, "\n".join(paragraphs))]
    else:
        from pypdf import PdfReader
        reader = PdfReader(path)
        if len(reader.pages) > 500:
            raise ValueError("PDF超过500页，请拆分后上传")
        pages = [(index + 1, page.extract_text() or "") for index, page in enumerate(reader.pages)]
    if sum(len(content) for _, content in pages) > 2_000_000:
        raise ValueError("提取正文过大，请拆分文档")
    if not any(content.strip() for _, content in pages):
        raise ValueError("未提取到有效文字，请上传文字版文档")
    chunks = []
    for page, content in pages:
        clean = "\n".join(line.strip() for line in content.splitlines() if line.strip())
        for start in range(0, len(clean), 500):
            part = clean[start:start + 600]
            if part.strip():
                ordinal = len(chunks)
                identifier = hashlib.sha256(f"{version.id}:{ordinal}:{part}".encode()).hexdigest()
                chunks.append(SupportChunk(id=identifier, version_id=version.id, ordinal=ordinal, content=part, page=page))
    return pages, chunks


def ingest(factory, job_id, token):
    with factory() as db:
        job = db.get(KnowledgeJob, job_id)
        version = db.get(SupportVersion, job.version_id)
        document = db.get(SupportDocument, version.document_id)
        if job.job_type == "cleanup":
            rag.milvus().delete(config.COLLECTION, filter="version_id == " + json.dumps(version.id))
            with db.begin_nested():
                safe_path(version.storage_key).unlink(missing_ok=True)
            job.status, job.stage = "done", "cleaned"
            db.commit()
            return
        if document.deleted_at:
            job.status = "cancelled"
            db.commit()
            return
        version.index_status = job.stage = "parsing"
        db.commit()
        pages, chunks = parse_file(version)
        version.original_text = "\n\n".join(content for _, content in pages)
        db.query(SupportChunk).filter_by(version_id=version.id).delete()
        db.add_all(chunks)
        version.index_status = job.stage = "embedding"
        db.commit()
        rag.collection_check()
        for offset in range(0, len(chunks), 10):
            batch = chunks[offset:offset + 10]
            vectors = rag.embeddings([chunk.content for chunk in batch])
            db.refresh(job)
            if job.lease_token != token:
                return
            db.refresh(document)
            if document.deleted_at:
                job.status = "cancelled"
                db.commit()
                return
            job.lease_until = datetime.utcnow() + timedelta(minutes=5)
            db.commit()
            rows = [{"chunk_id": chunk.id, "embedding": vector, "document_id": document.id, "version_id": version.id,
                     "domain": "customer_service", "category": document.category, "scope_key": document.scope_key,
                     "text": chunk.content, "source_title": document.title} for chunk, vector in zip(batch, vectors)]
            rag.milvus().upsert(config.COLLECTION, rows)
        version.index_status = job.stage = "indexing"
        db.commit()
        rag.milvus().flush(config.COLLECTION)
        count = rag.milvus().query(config.COLLECTION, filter="version_id == " + json.dumps(version.id),
                                   output_fields=["count(*)"], consistency_level="Strong")[0]["count(*)"]
        if count != len(chunks):
            raise RuntimeError("向量条数核验未通过")
        probe = rag.milvus().search(config.COLLECTION, data=[rag.embeddings([chunks[0].content])[0]], limit=1,
                                    filter="version_id == " + json.dumps(version.id), output_fields=["version_id"], consistency_level="Strong")
        if not probe or not probe[0]:
            raise RuntimeError("索引检索验证未通过")
        db.refresh(job)
        if job.lease_token != token:
            return
        version.index_status, version.model_fingerprint = "ready", config.FINGERPRINT
        job.status, job.stage, job.error = "done", "ready", None
        db.commit()


def publish(db, version_id, revision, admin_id):
    version = db.get(SupportVersion, version_id)
    if not version:
        raise HTTPException(404, "版本不存在")
    document = db.query(SupportDocument).filter_by(id=version.document_id).with_for_update().first()
    if document.deleted_at or document.revision != revision:
        raise HTTPException(409, "文档已变更，请刷新后审核")
    if version.index_status != "ready" or version.model_fingerprint != config.FINGERPRINT:
        raise HTTPException(409, "版本尚未完成索引验证")
    if version.valid_to and version.valid_to <= datetime.utcnow():
        raise HTTPException(409, "该版本已过期")
    if document.active_version_id and document.active_version_id != version.id:
        previous = db.get(SupportVersion, document.active_version_id)
        previous.review_status = "retired"
    document.active_version_id, document.enabled = version.id, True
    document.revision += 1
    version.review_status = "published"
    db.add(SupportAudit(actor_id=admin_id, action="knowledge.publish", target_id=document.id, detail={"version_id": version.id}))
    db.commit()
    return {"published": True, "revision": document.revision}
