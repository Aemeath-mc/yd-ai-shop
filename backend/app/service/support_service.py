import re
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import text

from app.models.admin import Admin
from app.models.support import SupportAudit, SupportEvent, SupportJob, SupportMessage, SupportSession
from app.models.user import AppUser
from app.service.support_permissions import capabilities


def message_out(row):
    return {"id": row.id, "seq": row.seq, "sender_type": row.sender_type, "content": row.content,
            "payload": row.payload, "created_at": row.created_at.isoformat() + "Z"}


def session_out(db, row):
    user = db.get(AppUser, row.user_id)
    last = db.query(SupportMessage).filter_by(session_id=row.id).order_by(SupportMessage.seq.desc()).first()
    return {"id": row.id, "state": row.state, "version": row.version, "assigned_admin_id": row.assigned_admin_id,
            "nickname": (user.nickname or user.username) if user else "已注销用户", "last_seq": row.last_seq,
            "last_message": last.content[:80] if last else "新咨询", "last_message_at": row.last_message_at.isoformat() + "Z"}


def event(db, session, kind, payload=None):
    if db.bind.dialect.name == "postgresql":
        db.execute(text("select pg_advisory_xact_lock(721098331)"))
    db.add(SupportEvent(session_id=session.id, event_type=kind,
                        payload={"session_version": session.version, "state": session.state, **(payload or {})}))
    db.flush()


def append_message(db, session, sender, content, sender_id=None, client_id=None, payload=None):
    session.last_seq += 1
    session.last_message_at = datetime.utcnow()
    row = SupportMessage(session_id=session.id, seq=session.last_seq, sender_type=sender, sender_id=sender_id,
                         content=content, client_message_id=client_id, payload=payload)
    db.add(row)
    db.flush()
    event(db, session, "message.created", {"message": message_out(row)})
    return row


def own(db, session_id, user_id=None, admin_id=None, lock=False):
    query = db.query(SupportSession).filter_by(id=session_id)
    row = query.populate_existing().with_for_update().first() if lock else query.first()
    if not row:
        raise HTTPException(404, "会话不存在")
    if user_id is not None and row.user_id != user_id:
        raise HTTPException(404, "会话不存在")
    if admin_id is not None:
        grants = capabilities(db, admin_id)
        if "support.supervisor" not in grants and not (
            "support.agent" in grants and (row.state == "waiting" or row.assigned_admin_id == admin_id)
        ):
            raise HTTPException(403, "没有该会话的访问权限")
    return row


def create_session(db, user_id):
    db.query(AppUser).filter_by(id=user_id).with_for_update().first()
    row = db.query(SupportSession).filter(SupportSession.user_id == user_id, SupportSession.state != "ended").first()
    if not row:
        row = SupportSession(user_id=user_id)
        db.add(row)
        db.flush()
        append_message(db, row, "system", "您好，云东AI购客服为您服务。可咨询商城问题、查询订单，也可转人工。")
    db.commit()
    return session_out(db, row)


def check_version(row, version):
    if row.version != version:
        raise HTTPException(409, "会话状态已变化，请刷新后重试")


def explicit_handoff(content):
    return bool(re.fullmatch(r"(?:请|帮我|我要|我想|想|需要|麻烦)?\s*(?:转|找|接|联系|接入)?\s*人工(?:客服|服务)?[！!。\s]*", content))


def handoff_locked(db, row):
    if row.state == "ended":
        raise HTTPException(409, "会话已结束，请点击新咨询")
    if row.state == "ai":
        row.state = "waiting"
        row.version += 1
        append_message(db, row, "system", "已为您转接人工客服，请稍候。您可继续留言，坐席接入后会看到。")
        event(db, row, "session.state_changed")
        event(db, row, "queue.changed")


def send_user(db, session_id, user_id, data):
    row = own(db, session_id, user_id=user_id, lock=True)
    previous = db.query(SupportMessage).filter_by(session_id=row.id, sender_type="user", client_message_id=data.client_message_id).first()
    if previous:
        if previous.content != data.content:
            raise HTTPException(409, "重试标识已用于另一条消息")
        return {"session": session_out(db, row), "message": message_out(previous)}
    check_version(row, data.expected_version)
    if row.state == "ended":
        raise HTTPException(409, "会话已结束，请点击新咨询")
    recent = db.query(SupportMessage).filter(SupportMessage.session_id == row.id, SupportMessage.sender_type == "user",
                                           SupportMessage.created_at > datetime.utcnow() - timedelta(minutes=1)).count()
    if recent >= 20:
        raise HTTPException(429, "消息发送过于频繁，请稍后重试")
    message = append_message(db, row, "user", data.content, user_id, data.client_message_id)
    if explicit_handoff(data.content):
        handoff_locked(db, row)
    elif row.state == "ai":
        db.add(SupportJob(session_id=row.id, message_id=message.id, expected_version=row.version))
    db.commit()
    return {"session": session_out(db, row), "message": message_out(message)}


def change_state(db, session_id, admin_id, action, data):
    row = own(db, session_id, admin_id=admin_id, lock=True)
    if action == "accept" and row.state == "human" and row.assigned_admin_id == admin_id:
        return session_out(db, row)
    check_version(row, data.expected_version)
    if action == "accept":
        if row.state != "waiting":
            raise HTTPException(409, "该会话已被接入或已结束")
        row.state, row.assigned_admin_id = "human", admin_id
        content = "客服已接入，您可以直接对话。"
    elif action == "end":
        if row.state not in {"human", "waiting"}:
            raise HTTPException(409, "当前会话不能结束")
        row.state, row.ended_at = "ended", datetime.utcnow()
        content = "会话已结束。"
    else:
        target = db.get(Admin, data.admin_id)
        if row.state != "human" or not target or not target.enabled or "support.agent" not in capabilities(db, data.admin_id):
            raise HTTPException(409, "目标坐席不可用或会话不在人工状态")
        row.assigned_admin_id = data.admin_id
        content = "服务坐席已调整，将由接入坐席继续为您服务。"
    row.version += 1
    append_message(db, row, "system", content)
    event(db, row, "session.state_changed")
    event(db, row, "queue.changed")
    db.add(SupportAudit(actor_id=admin_id, action=action, target_id=row.id,
                        detail={"assigned_admin_id": row.assigned_admin_id, "reason": data.reason}))
    db.commit()
    return session_out(db, row)


def send_admin(db, session_id, admin_id, data):
    row = own(db, session_id, admin_id=admin_id, lock=True)
    previous = db.query(SupportMessage).filter_by(session_id=row.id, sender_type="agent", client_message_id=data.client_message_id).first()
    if previous:
        if previous.content != data.content:
            raise HTTPException(409, "重试标识已用于另一条消息")
        return message_out(previous)
    check_version(row, data.expected_version)
    if row.state != "human" or row.assigned_admin_id != admin_id:
        raise HTTPException(409, "仅当前接入坐席可回复人工会话")
    message = append_message(db, row, "agent", data.content, admin_id, data.client_message_id)
    db.commit()
    return message_out(message)
