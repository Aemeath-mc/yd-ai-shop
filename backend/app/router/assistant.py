import asyncio
import json
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.db.postgres import SessionLocal, get_db
from app.models.assistant import AssistantCheckoutDraft, AssistantOperation
from app.schemas.assistant import GuideConfirmIn, GuideMessageIn, GuideSpeakIn
from app.service import assistant_voice_service
from app.service.assistant_checkout_service import AssistantCheckoutService
from app.service.assistant_service import begin_message, create_session, own_session, run_message
from app.service.tracking_service import record_success
from app.utils.assistant_config import CUSTOMER_SERVICE_CONTACT, DASHSCOPE_API_KEY, GUIDE_ENABLED, GUIDE_MODEL, GUIDE_VOICE_MODEL
from app.utils.user_deps import get_current_user, get_optional_user


def require_guide():
    if not GUIDE_ENABLED:
        raise HTTPException(503, "AI导购暂未启用")


router = APIRouter(prefix="/assistant", tags=["商城AI导购"])


def guide_session_factory():
    return SessionLocal


@router.get("/config")
def read_config():
    return {"enabled": GUIDE_ENABLED, "model": GUIDE_MODEL, "voice_model": GUIDE_VOICE_MODEL,
            "configured": bool(DASHSCOPE_API_KEY), "max_recording_seconds": 30}


@router.get("/support")
def read_support():
    return {"contact": CUSTOMER_SERVICE_CONTACT, "message": CUSTOMER_SERVICE_CONTACT or "暂未接入客服，请联系商城运营人员"}


@router.post("/sessions", status_code=201)
def new_session(user=Depends(get_optional_user), db: Session = Depends(get_db)):
    require_guide()
    return create_session(db, user.id if user else None)


@router.get("/sessions/{session_id}")
def read_session(session_id: str, user=Depends(get_optional_user), anonymous_token: str = Header("", alias="X-Guide-Token"),
                 db: Session = Depends(get_db)):
    session = own_session(db, session_id, user.id if user else None, anonymous_token)
    state = dict(session.state)
    if state.get("checkout") and user:
        draft = db.get(AssistantCheckoutDraft, state["checkout"]["draft_id"])
        if draft:
            state["checkout"] = AssistantCheckoutService.to_out(draft)
    return {"session_id": session_id, "state": state, "busy": bool(session.running_request and session.busy_until and session.busy_until > datetime.utcnow())}


@router.post("/sessions/{session_id}/claim")
def claim_session(session_id: str, user=Depends(get_current_user), anonymous_token: str = Header("", alias="X-Guide-Token"),
                  db: Session = Depends(get_db)):
    session = own_session(db, session_id, user.id, anonymous_token, lock=True)
    if session.running_request and session.busy_until and session.busy_until > datetime.utcnow():
        raise HTTPException(409, "导购仍在处理，请稍后登录恢复")
    if session.user_id is None:
        session.user_id = user.id
        session.expires_at = datetime.utcnow() + timedelta(days=7)
        public_fields = {"messages", "event_seq", "recommendations", "detail", "details", "search", "shown_ids", "last_answer", "last_request_id"}
        session.state = {key: value for key, value in session.state.items() if key in public_fields}
        db.commit()
    return {"session_id": session.id, "anonymous_token": None, "state": session.state}


@router.post("/sessions/{session_id}/messages")
async def post_message(session_id: str, data: GuideMessageIn, request: Request, user=Depends(get_optional_user),
                       anonymous_token: str = Header("", alias="X-Guide-Token"), db: Session = Depends(get_db),
                       session_factory=Depends(guide_session_factory)):
    require_guide()
    user_id = user.id if user else None
    state, replay = begin_message(db, session_id, user_id, anonymous_token, data)
    queue = asyncio.Queue()
    loop = asyncio.get_running_loop()

    async def stream():
        if replay is not None:
            for event in replay:
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
            return
        task = asyncio.create_task(asyncio.to_thread(run_message, session_factory, session_id, user_id, data, state,
                                                     lambda event: loop.call_soon_threadsafe(queue.put_nowait, event), request))
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=5)
                except asyncio.TimeoutError:
                    if task.done():
                        task.result()
                        break
                    yield ": heartbeat\n\n"
                    continue
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
                if event["type"] == "done":
                    break
            await task
        finally:
            if not task.done():
                task.add_done_callback(lambda finished: finished.exception() if not finished.cancelled() else None)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/checkouts/{draft_id}")
def read_checkout(draft_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return AssistantCheckoutService.to_out(AssistantCheckoutService(db).own(draft_id, user.id))


@router.post("/checkouts/{draft_id}/confirm")
def confirm_checkout(draft_id: str, data: GuideConfirmIn, request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    require_guide()
    try:
        result = AssistantCheckoutService(db).confirm(draft_id, user.id, data.version)
        record_success(request, "order_created", order_id=result["order"]["id"])
        return result
    except ValueError as error:
        db.rollback()
        raise HTTPException(400, str(error)) from error


def voice_session(db, session_id, user, token):
    session = own_session(db, session_id, user.id if user else None, token, lock=True)
    now = datetime.utcnow().timestamp()
    recent = [value for value in session.state.get("voice_times", []) if value > now - 60]
    if len(recent) >= 12:
        raise HTTPException(429, "语音使用较频繁，请稍后再试")
    session.state = {**session.state, "voice_times": recent + [now]}
    db.commit()
    return session


@router.post("/sessions/{session_id}/voice/transcribe")
async def transcribe_audio(session_id: str, request: Request, user=Depends(get_optional_user),
                           anonymous_token: str = Header("", alias="X-Guide-Token"), db: Session = Depends(get_db)):
    require_guide()
    voice_session(db, session_id, user, anonymous_token)
    recording = bytearray()
    async for chunk in request.stream():
        recording.extend(chunk)
        if len(recording) > 1024 * 1024:
            raise HTTPException(413, "录音超过大小限制")
    try:
        text = await asyncio.to_thread(assistant_voice_service.transcribe, bytes(recording))
        return {"text": text, "model": GUIDE_VOICE_MODEL}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except (RuntimeError, httpx.HTTPError) as error:
        raise HTTPException(502, str(error) if isinstance(error, RuntimeError) else "语音连接失败，请重试") from error


@router.post("/sessions/{session_id}/voice/speak")
async def speak_answer(session_id: str, data: GuideSpeakIn, user=Depends(get_optional_user),
                       anonymous_token: str = Header("", alias="X-Guide-Token"), db: Session = Depends(get_db)):
    require_guide()
    session = voice_session(db, session_id, user, anonymous_token)
    operation = db.get(AssistantOperation, f"message:{session_id}:{data.request_id}")
    if not operation or not operation.result.get("complete") or session.state.get("last_request_id") != data.request_id:
        raise HTTPException(409, "只可播报当前已完成的导购回复")
    try:
        audio = await asyncio.to_thread(assistant_voice_service.synthesize, operation.result["answer"])
        return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except (ValueError, RuntimeError, httpx.HTTPError) as error:
        raise HTTPException(502, str(error) if isinstance(error, (ValueError, RuntimeError)) else "语音连接失败，请查看文字回复") from error
