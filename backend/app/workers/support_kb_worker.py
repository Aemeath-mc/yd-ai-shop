import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import or_, select

from app.db.postgres import SessionLocal
from app.models.support import new_id
from app.models.support_knowledge import KnowledgeJob, SupportVersion
from app.service.support_ingestion_service import ingest
from app.service.support_rag_service import EmbeddingConfigError


logger = logging.getLogger("support.kb")


def tick(factory=SessionLocal):
    with factory() as db:
        now = datetime.utcnow()
        job = db.query(KnowledgeJob).filter(KnowledgeJob.next_run_at <= now,
                or_(KnowledgeJob.status == "queued", (KnowledgeJob.status == "running") & (KnowledgeJob.lease_until < now)))
        active = db.query(KnowledgeJob.version_id).filter(KnowledgeJob.status == "running", KnowledgeJob.lease_until > now).subquery()
        job = job.filter(~KnowledgeJob.version_id.in_(select(active.c.version_id)))
        job = job.order_by(KnowledgeJob.created_at).with_for_update(skip_locked=True).first()
        if not job:
            return False
        job.status, job.lease_token = "running", new_id()
        job.lease_until = now + timedelta(minutes=5)
        job.attempts += 1
        identifier, token = job.id, job.lease_token
        db.commit()
    try:
        ingest(factory, identifier, token)
    except Exception as error:
        with factory() as db:
            job = db.query(KnowledgeJob).filter_by(id=identifier, lease_token=token).with_for_update().first()
            if job:
                deterministic = isinstance(error, (ValueError, FileNotFoundError, EmbeddingConfigError))
                job.status = "failed" if deterministic or job.attempts >= 3 else "queued"
                job.error = str(error)[:450] if deterministic else f"{type(error).__name__}：入库服务失败，请检查连接或模型配置后重试"
                job.next_run_at = datetime.utcnow() + timedelta(seconds=[10, 60, 300][min(job.attempts - 1, 2)])
                version = db.get(SupportVersion, job.version_id)
                if version and job.job_type == "ingest":
                    version.index_status = "failed" if job.status == "failed" else "queued"
                db.commit()
        logger.warning("Knowledge task failed: %s (%s)", identifier, type(error).__name__)
    return True


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            if not tick():
                time.sleep(2)
        except KeyboardInterrupt:
            break
        except Exception as error:
            logger.error("Worker unavailable (%s)", type(error).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
