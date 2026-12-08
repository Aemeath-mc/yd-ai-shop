from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.support import SupportMessage, SupportSession
from app.models.admin import Admin
from app.schemas.support import AssignIn, MessageIn, StateIn
from app.service.support_permissions import capabilities, require
from app.service.support_service import change_state, message_out, own, send_admin, session_out

router = APIRouter(prefix="/admin/support", tags=["admin/support"])


@router.get("/staff")
def staff(admin=Depends(require("support.supervisor")), db: Session = Depends(get_db)):
    return {"items": [{"id": row.id, "nickname": row.nickname or row.username} for row in db.query(Admin).filter_by(enabled=True)
                      if "support.agent" in capabilities(db, row.id)]}


@router.get("/capabilities")
def read_capabilities(admin=Depends(require("support.agent", "support.supervisor", "support.kb.manage", "support.kb.publish")), db: Session = Depends(get_db)):
    return {"capabilities": sorted(capabilities(db, admin.id))}


@router.get("/sessions")
def list_sessions(state: str = Query("waiting"), admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    query = db.query(SupportSession).filter(SupportSession.state == state)
    if "support.supervisor" not in capabilities(db, admin.id):
        query = query.filter((SupportSession.assigned_admin_id == admin.id) | (SupportSession.state == "waiting"))
    rows = query.order_by(SupportSession.last_message_at.desc()).limit(100).all()
    human_query = db.query(SupportSession).filter_by(state="human")
    if "support.supervisor" not in capabilities(db, admin.id):
        human_query = human_query.filter_by(assigned_admin_id=admin.id)
    return {"items": [session_out(db, row) for row in rows], "counts": {
        "waiting": db.query(SupportSession).filter_by(state="waiting").count(),
        "human": human_query.count(),
    }}


@router.get("/sessions/{session_id}/messages")
def read_messages(session_id: str, after_seq: int = Query(0, ge=0), admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    row = own(db, session_id, admin_id=admin.id)
    return {"session": session_out(db, row), "items": [message_out(message) for message in db.query(SupportMessage).filter(
        SupportMessage.session_id == row.id, SupportMessage.seq > after_seq).order_by(SupportMessage.seq).limit(200)]}


@router.post("/sessions/{session_id}/accept")
def accept(session_id: str, data: StateIn, admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    return change_state(db, session_id, admin.id, "accept", data)


@router.post("/sessions/{session_id}/messages", status_code=202)
def send(session_id: str, data: MessageIn, admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    return send_admin(db, session_id, admin.id, data)


@router.post("/sessions/{session_id}/end")
def end(session_id: str, data: StateIn, admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    return change_state(db, session_id, admin.id, "end", data)


@router.post("/sessions/{session_id}/assign")
def assign(session_id: str, data: AssignIn, admin=Depends(require("support.supervisor")), db: Session = Depends(get_db)):
    return change_state(db, session_id, admin.id, "assign", data)


@router.get("/events")
async def events(request: Request, after_event_id: int = Query(0, ge=0), admin=Depends(require("support.agent", "support.supervisor")), db: Session = Depends(get_db)):
    from app.service.support_event_service import stream_response
    admin_id = admin.id
    db.rollback()
    return stream_response(request.headers["Authorization"].split(" ", 1)[1], admin_id, "admin", after_event_id)
