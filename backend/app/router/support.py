from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.support import SupportEvent, SupportMessage, SupportSession
from app.schemas.support import MessageIn, StateIn
from app.service.support_service import create_session, message_out, own, send_user, session_out
from app.utils.support_config import ENABLED, HOTLINE, SERVICE_HOURS
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/support", tags=["商城客服"])


@router.get("/config")
def config():
    return {"enabled": ENABLED, "service_hours": SERVICE_HOURS, "hotline": HOTLINE, "queue_enabled": ENABLED}


@router.get("/sessions/current")
def current(user=Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(SupportSession).filter(SupportSession.user_id == user.id, SupportSession.state != "ended").first()
    return session_out(db, row) if row else None


@router.post("/sessions", status_code=201)
def new(user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not ENABLED:
        raise HTTPException(503, "客服暂未启用")
    return create_session(db, user.id)


@router.get("/sessions/{session_id}/messages")
def messages(session_id: str, after_seq: int = Query(0, ge=0), user=Depends(get_current_user), db: Session = Depends(get_db)):
    row = own(db, session_id, user_id=user.id)
    return {"session": session_out(db, row), "items": [message_out(message) for message in db.query(SupportMessage).filter(
        SupportMessage.session_id == row.id, SupportMessage.seq > after_seq).order_by(SupportMessage.seq).limit(200)]}


@router.post("/sessions/{session_id}/messages", status_code=202)
def post_message(session_id: str, data: MessageIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return send_user(db, session_id, user.id, data)


@router.post("/sessions/{session_id}/handoff")
def handoff(session_id: str, data: StateIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    from app.service.support_service import handoff_locked, check_version
    row = own(db, session_id, user_id=user.id, lock=True)
    check_version(row, data.expected_version)
    handoff_locked(db, row)
    db.commit()
    return session_out(db, row)


@router.get("/events")
async def events(request: Request, after_event_id: int = Query(0, ge=0), session_id: str | None = None,
                 user=Depends(get_current_user), db: Session = Depends(get_db)):
    from app.service.support_event_service import stream_response
    if session_id:
        own(db, session_id, user_id=user.id)
    user_id = user.id
    db.rollback()
    return stream_response(request.headers["Authorization"].split(" ", 1)[1], user_id, "user", after_event_id, session_id)
