import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.shopping_guide import guide_checkpointer
from app.db.postgres import SessionLocal
from app.models.assistant import AssistantCheckoutDraft, AssistantOperation, AssistantSession


def main():
    with SessionLocal() as db, guide_checkpointer() as saver:
        expired = db.query(AssistantSession).filter(AssistantSession.expires_at < datetime.utcnow()).all()
        count = 0
        for session in expired:
            if session.running_request and session.busy_until and session.busy_until > datetime.utcnow():
                continue
            saver.delete_thread(session.id)
            db.query(AssistantOperation).filter(AssistantOperation.session_id == session.id).delete()
            db.query(AssistantCheckoutDraft).filter(AssistantCheckoutDraft.session_id == session.id).delete()
            db.delete(session)
            count += 1
        db.query(AssistantCheckoutDraft).filter(AssistantCheckoutDraft.status == "ready",
                                                AssistantCheckoutDraft.expires_at < datetime.utcnow()).update({"status": "expired"})
        db.commit()
    print(f"已清理 {count} 个过期会话，保留真实订单与支付记录。")


if __name__ == "__main__":
    main()
