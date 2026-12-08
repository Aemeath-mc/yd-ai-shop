import asyncio
import json

from fastapi.responses import StreamingResponse
from jwt import PyJWTError

from app.db.postgres import SessionLocal
from app.models.admin import Admin
from app.models.support import SupportEvent, SupportSession
from app.models.user import AppUser
from app.service.support_permissions import capabilities
from app.utils.security import decode_access_token


def stream_response(token, subject_id, role, cursor, session_id=None):
    async def stream():
        nonlocal cursor
        for _ in range(240):
            try:
                payload = decode_access_token(token)
                if payload.get("role") != role or int(payload.get("sub", "0")) != subject_id:
                    raise ValueError()
            except (PyJWTError, ValueError, TypeError):
                yield 'data: {"type":"error","message":"登录已过期，请重新登录"}\n\n'
                return
            needs_resync = False
            with SessionLocal() as db:
                actor = db.get(Admin if role == "admin" else AppUser, subject_id)
                if not actor or not actor.enabled:
                    yield 'data: {"type":"error","message":"账号不可用"}\n\n'
                    return
                if cursor:
                    previous = db.get(SupportEvent, cursor)
                    if not previous:
                        needs_resync = True
                        cursor = 0
                query = db.query(SupportEvent).join(SupportSession, SupportSession.id == SupportEvent.session_id)
                if role == "admin":
                    grants = capabilities(db, subject_id)
                    if not grants.intersection({"support.agent", "support.supervisor"}):
                        yield 'data: {"type":"error","message":"客服权限已变更"}\n\n'
                        return
                    if "support.supervisor" not in grants:
                        query = query.filter((SupportSession.state == "waiting") | (SupportSession.assigned_admin_id == subject_id) | (SupportEvent.event_type == "queue.changed"))
                else:
                    query = query.filter(SupportSession.user_id == subject_id)
                if session_id:
                    query = query.filter(SupportEvent.session_id == session_id)
                rows = query.filter(SupportEvent.id > cursor).order_by(SupportEvent.id).limit(100).all()
                events = [{"event_id": row.id, "type": row.event_type, "session_id": row.session_id, **row.payload} for row in rows]
            if needs_resync:
                yield 'data: {"type":"resync.required"}\n\n'
            for item in events:
                cursor = item["event_id"]
                yield f"id: {cursor}\ndata: " + json.dumps(item, ensure_ascii=False) + "\n\n"
            if not events:
                yield 'data: {"type":"heartbeat"}\n\n'
            await asyncio.sleep(2)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
