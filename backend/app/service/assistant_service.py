import copy
import hashlib
import re
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

from app.agents.shopping_guide_prompt import POLICY_REPLY
from app.models.assistant import AssistantCheckoutDraft, AssistantOperation, AssistantSession
from app.service.assistant_checkout_service import AssistantCheckoutService, snapshot_hash
from app.service.assistant_tool_service import GuideContext


def anonymous_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def own_session(db, session_id, user_id, anonymous_token, lock=False):
    query = db.query(AssistantSession).filter(AssistantSession.id == session_id)
    session = (query.with_for_update() if lock else query).populate_existing().first()
    if session is None or session.expires_at <= datetime.utcnow():
        raise HTTPException(404, "导购会话不存在或已过期")
    if session.user_id is not None:
        allowed = user_id is not None and session.user_id == user_id
    else:
        allowed = bool(anonymous_token) and secrets.compare_digest(session.anonymous_hash, anonymous_hash(anonymous_token))
    if not allowed:
        raise HTTPException(404, "导购会话不存在或已过期")
    return session


def create_session(db, user_id):
    token = secrets.token_urlsafe(32)
    session = AssistantSession(id=secrets.token_urlsafe(24), user_id=user_id, anonymous_hash=anonymous_hash(token),
                               state={"messages": [], "event_seq": 0},
                               expires_at=datetime.utcnow() + timedelta(days=7 if user_id else 1))
    db.add(session)
    db.commit()
    return {"session_id": session.id, "anonymous_token": token if user_id is None else None, "state": session.state}


def begin_message(db, session_id, user_id, anonymous_token, data):
    session = own_session(db, session_id, user_id, anonymous_token, lock=True)
    fingerprint = snapshot_hash(data.model_dump())
    operation_id = f"message:{session_id}:{data.request_id}"
    operation = db.get(AssistantOperation, operation_id)
    if operation:
        if operation.result.get("fingerprint") != fingerprint:
            raise HTTPException(409, "请求标识已使用，请重新发送")
        if operation.result.get("complete"):
            return None, operation.result["events"]
        raise HTTPException(409, "本次请求正在处理或已中断，请恢复会话后重新发送")
    now = datetime.utcnow()
    if session.running_request and session.busy_until and session.busy_until > now:
        raise HTTPException(409, "上一条消息正在处理，请稍候")
    recent = [value for value in session.state.get("request_times", []) if value > now.timestamp() - 60]
    if len(recent) >= 15:
        raise HTTPException(429, "发送较频繁，请稍后再试")
    state = copy.deepcopy(session.state)
    state["request_times"] = recent + [now.timestamp()]
    if state.get("checkout") and re.search(r"改|换|地址|数量|规格|支付方式|重新|不要|取消", data.message):
        draft = db.get(AssistantCheckoutDraft, state["checkout"]["draft_id"])
        if draft and draft.status == "ready":
            draft.status = "invalid"
            state["checkout"]["status"] = "invalid"
    if data.action and data.action.type in {"detail", "prepare_checkout"} and state.get("checkout"):
        draft = db.get(AssistantCheckoutDraft, state["checkout"]["draft_id"])
        if draft and draft.status == "ready":
            draft.status = "invalid"
            state["checkout"]["status"] = "invalid"
    session.state = state
    session.running_request = data.request_id
    session.busy_until = now + timedelta(seconds=180)
    db.add(AssistantOperation(id=operation_id, session_id=session_id, user_id=user_id,
                              result={"fingerprint": fingerprint, "complete": False}))
    db.commit()
    return state, None


def execute_action(context, action):
    if action.type == "detail":
        return context.call("get_goods_detail", {"goods_id": action.goods_id, "spec": action.spec or None})
    if action.type == "add_to_cart":
        return context.call("add_to_cart", {"goods_id": action.goods_id, "spec": action.spec,
                                             "detail_ref": action.detail_ref, "quantity": action.quantity})
    if action.type == "list_addresses":
        return context.call("list_addresses", {})
    if action.type == "view_cart":
        return context.call("get_cart", {})
    return context.call("prepare_checkout", {"source": action.source, "items": [item.model_dump() for item in action.items] or None,
                                              "cart_ids": action.cart_ids or None, "address_id": action.address_id,
                                              "payment_method": action.payment_method, "draft_id": action.draft_id})


def verified_answer(context, answer):
    results = context.results
    succeeded = {item["tool"] for item in results if item["result"].get("status") == "ok"}
    if "add_to_cart" in succeeded:
        return "已加入购物车，可在右侧查看最新数量；需要购买时可准备待确认订单。"
    if "prepare_checkout" in succeeded:
        return "待确认卡已准备，请核对商品、收货地址和支付方式，再点击「确认下单并支付」。当前尚未创建订单或扣款。"
    if any(item["result"].get("status") == "login_required" for item in results):
        return "请先登录，再继续加购或准备下单。"
    if any(item["result"].get("status") == "needs_address" for item in results):
        return "请先选择收货地址；如果还没有地址，请到「收货地址」页面添加后继续。"
    errors = [item["result"]["message"] for item in results if item["result"].get("status") == "error"]
    if errors and not succeeded:
        return errors[-1]
    details = [item["result"] for item in results if item["tool"] == "get_goods_detail" and item["result"].get("status") == "ok"]
    if details:
        lines = []
        for detail in details[-6:]:
            selected = detail["selected"]
            if selected:
                lines.append(f"{detail['name']}：{selected['spec'] or '默认规格'}，现价 ¥{selected['price']}，库存 {selected['stock']}。")
            else:
                options = "；".join(f"{spec['name']}：{'、'.join(spec['values'])}" for spec in detail["specs"])
                lines.append(f"{detail['name']}可选规格：{options or '请查看商品卡'}。选好规格后可查看现价与库存。")
        return "\n".join(lines) + "\n请核对商品卡后选择加购或立即购买。"
    searches = [item["result"] for item in results if item["tool"] == "search_goods" and item["result"].get("status") == "ok"]
    if searches:
        recommendations = searches[-1]["items"]
        if not recommendations:
            return "暂无符合条件的在售商品，可以调整预算、关键词或规格再试。"
        lines = [f"为你找到 {len(recommendations)} 件符合条件的商品："]
        lines.extend(f"{item['index']}. {item['name']}，¥{item['min_price']} 起。{item['reason']}" for item in recommendations)
        return "\n".join(lines) + "\n点击商品或告诉我第几件，再查看具体规格、现价和库存。"
    if "list_addresses" in succeeded:
        return "请选择右侧列出的收货地址；同一城市有多个地址时，请明确具体编号。"
    if "get_cart" in succeeded:
        return "购物车已刷新，请在右侧明确选择需要结算的商品。"
    knowledge = [item["result"] for item in results if item["tool"] == "search_kb"]
    if knowledge:
        return "\n".join(f"{item['content']}\n来源：{item['title']}" for item in knowledge[-1].get("items", [])) or "没有检索到相关资料，只能依据已有商品详情说明，请选择具体商品。"
    if re.search(r"\d|[¥￥]|已加|加入成功|加购成功", answer):
        return "请先选择具体商品，再查询真实规格、价格和库存。"
    if context.action:
        return {"detail": "商品详情已查询，请选择规格后加购或立即购买。", "list_addresses": "请选择本人的收货地址。",
                "view_cart": "购物车已刷新，请明确选择需要结算的商品。"}.get(context.action.type, "尚未完成操作，请核对选择后重试。")
    if context.has_intent("add_to_cart") and "add_to_cart" not in succeeded:
        return "尚未加入购物车，请先选择商品和完整规格，再点击「加入购物车」。"
    if context.has_intent("prepare_checkout") and "prepare_checkout" not in succeeded:
        return "尚未生成有效确认卡，请先选好商品、规格和收货地址，再准备下单。"
    if re.search(r"(已经|已).{0,4}(下单|付款|支付|扣款|创建订单|生成订单)", answer):
        return "请以右侧商品卡和订单页面的实际状态为准；购买前需要核对确认卡。"
    if re.search(r"(已生成|已准备|已更新).{0,6}(确认|卡片|订单)", answer):
        return "尚未生成有效确认卡，请先选择完整商品信息和地址。"
    return answer[:1800] or "请告诉我想买什么商品、预算和规格要求。"


def run_message(session_factory, session_id, user_id, data, state, send, tracking_request=None):
    events = []
    sequence = state.get("event_seq", 0)

    def emit(kind, payload):
        nonlocal sequence
        sequence += 1
        event = {"session_id": session_id, "request_id": data.request_id, "event_seq": sequence,
                 "type": kind, "payload": jsonable_encoder(payload)}
        events.append(event)
        send(event)

    context = GuideContext(session_id=session_id, request_id=data.request_id, user_id=user_id, state=state,
                           session_factory=session_factory, emit=emit, message=data.message, action=data.action,
                           tracking_request=tracking_request)
    if state.get("checkout", {}).get("status") == "invalid":
        emit("checkout_invalidated", {"draft_id": state["checkout"]["draft_id"]})
    text = data.message.strip() or {"detail": "查看商品与规格", "add_to_cart": "加入购物车", "prepare_checkout": "准备待确认订单",
                                    "list_addresses": "选择收货地址", "view_cart": "查看购物车"}[data.action.type]
    state.setdefault("messages", []).append({"role": "user", "text": text, "request_id": data.request_id})
    try:
        if re.search(r"退货|退款|运费|保修|售后|包邮|七天无理由", data.message):
            answer = POLICY_REPLY
        elif data.action:
            execute_action(context, data.action)
            answer = verified_answer(context, "")
        else:
            from app.agents.shopping_guide import run_agent
            answer = verified_answer(context, run_agent(context))
        emit("assistant_delta", {"text": answer})
    except Exception:
        answer = "暂时无法完成本次处理，请稍后重试；已发生的加购可在购物车核对，不会自动重复执行。"
        emit("error", {"message": answer})
    state["messages"].append({"role": "assistant", "text": answer, "request_id": data.request_id})
    state["messages"] = state["messages"][-100:]
    state["last_answer"] = answer
    state["last_request_id"] = data.request_id
    state["event_seq"] = sequence + 1
    with session_factory() as db:
        session = db.query(AssistantSession).filter(AssistantSession.id == session_id).with_for_update().first()
        if session and session.running_request == data.request_id:
            state["voice_times"] = session.state.get("voice_times", state.get("voice_times", []))
            session.state = copy.deepcopy(state)
            session.running_request = None
            session.busy_until = None
            operation = db.get(AssistantOperation, f"message:{session_id}:{data.request_id}")
            final_event = {"session_id": session_id, "request_id": data.request_id, "event_seq": sequence + 1,
                           "type": "done", "payload": {}}
            operation.result = {**operation.result, "complete": True, "events": events + [final_event], "answer": answer}
            db.commit()
    emit("done", {})
