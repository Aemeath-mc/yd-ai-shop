import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import or_

from app.db.postgres import SessionLocal
from app.models.support import SupportJob, SupportMessage, SupportSession, new_id
from app.service.support_agent import run_agent
from app.service.support_rag_service import references_valid
from app.service.support_service import append_message, handoff_locked


logger = logging.getLogger("support.ai")


def tick(factory=SessionLocal, runner=run_agent):
    identifier = token = None
    with factory() as db:
        candidates = db.query(SupportJob.session_id).filter(
            or_(SupportJob.status == "queued", (SupportJob.status == "running") & (SupportJob.lease_until < datetime.utcnow()))
        ).distinct().limit(100).all()
        for (session_id,) in candidates:
            session = db.query(SupportSession).filter_by(id=session_id).with_for_update(skip_locked=True).first()
            if not session:
                continue
            jobs = db.query(SupportJob).filter(SupportJob.session_id == session_id, SupportJob.status.in_(["queued", "running"]))
            first = jobs.join(SupportMessage, SupportMessage.id == SupportJob.message_id).order_by(SupportMessage.seq).first()
            if not first or (first.status == "running" and first.lease_until > datetime.utcnow()):
                continue
            if session.state != "ai" or session.version != first.expected_version:
                first.status = "cancelled"
                db.commit()
                return True
            first.status, first.lease_token = "running", new_id()
            first.lease_until = datetime.utcnow() + timedelta(seconds=120)
            first.attempts += 1
            identifier, token = first.id, first.lease_token
            db.commit()
            break
    if not identifier:
        return False
    result = None
    failed = False
    started = time.monotonic()
    try:
        with factory() as db:
            job = db.get(SupportJob, identifier)
            result = runner(db, db.get(SupportSession, job.session_id), db.get(SupportMessage, job.message_id))
            if time.monotonic() - started > 45:
                raise TimeoutError("客服查询超时")
    except Exception as error:
        failed = True
        logger.warning("Support generation failed: %s (%s)", identifier, type(error).__name__)
        result = {"reply": "智能客服暂时无法完成本次查询，您可稍后重试或点击转人工。", "refs": [], "payload": None}
    with factory() as db:
        job = db.get(SupportJob, identifier)
        session = db.query(SupportSession).filter_by(id=job.session_id).populate_existing().with_for_update().first()
        db.refresh(job)
        if job.lease_token != token or job.status != "running":
            return True
        if session.state != "ai" or session.version != job.expected_version:
            job.status = "cancelled"
        elif result.get("handoff"):
            handoff_locked(db, session)
            job.status = "done"
        else:
            if not references_valid(db, result.get("refs", [])):
                result = {"reply": "相关资料刚刚更新，暂无法确认本次答案，请重新提问或转人工核实。", "payload": None}
            append_message(db, session, "ai", result["reply"], payload=result.get("payload"))
            job.status = "failed" if failed else "done"
            job.error = "模型或检索服务不可用" if failed else None
        db.commit()
    return True


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            if not tick():
                time.sleep(1)
        except KeyboardInterrupt:
            break
        except Exception as error:
            logger.error("Worker unavailable (%s)", type(error).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
