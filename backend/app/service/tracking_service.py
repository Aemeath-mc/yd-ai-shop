import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.postgres import SessionLocal
from app.models.goods import Goods
from app.models.tracking import TrackingEvent
from app.schemas.tracking import clean_path


EVENT_LABELS = {"page_view": "页面浏览", "goods_impression": "商品曝光", "goods_click": "商品点击",
                "goods_view": "商品详情浏览", "add_to_cart": "成功加购", "checkout_view": "进入结算", "order_created": "成功下单"}


def insert_events(db, rows):
    if not rows:
        return 0
    insert = postgres_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    result = db.execute(insert(TrackingEvent).values(rows).on_conflict_do_nothing())
    db.commit()
    return result.rowcount


def collect(db, events):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = [{**event.model_dump(mode="json"), "source": "browser", "created_at": now + timedelta(microseconds=index)} for index, event in enumerate(events)]
    return insert_events(db, rows)


def record_success(request, event_type, goods_id=None, order_id=None, event_id=None):
    if request is None:
        return
    try:
        visitor = str(UUID(request.headers.get("X-Visitor-Id", "")))
        session = str(UUID(request.headers.get("X-Visit-Session", "")))
    except (ValueError, TypeError):
        return
    try:
        with SessionLocal() as db:
            insert_events(db, [{"event_id": f"order:{order_id}" if order_id else event_id or str(uuid4()),
                "visitor_id": visitor, "session_id": session, "event_type": event_type,
                "path": clean_path(request.headers.get("X-Page-Path", "/other")), "goods_id": goods_id,
                "order_id": order_id, "source": "server", "created_at": datetime.now(timezone.utc).replace(tzinfo=None)}])
    except Exception:
        logging.getLogger(__name__).warning("经营埋点写入失败，购物请求已成功")


def overview(db, period):
    start = datetime.combine(period.start_date, datetime.min.time()) - timedelta(hours=8)
    end = datetime.combine(period.end_date + timedelta(days=1), datetime.min.time()) - timedelta(hours=8)
    query = db.query(TrackingEvent).filter(TrackingEvent.created_at >= start, TrackingEvent.created_at < end)
    grouped = query.with_entities(TrackingEvent.event_type, func.count(), func.count(func.distinct(TrackingEvent.visitor_id))).group_by(TrackingEvent.event_type).all()
    counts = {kind: {"count": count, "visitors": visitors} for kind, count, visitors in grouped}
    metrics = [{"event_type": kind, "label": label, **counts.get(kind, {"count": 0, "visitors": 0})} for kind, label in EVENT_LABELS.items()]
    page_query = query.filter(TrackingEvent.event_type == "page_view")
    visitors = page_query.with_entities(func.count(func.distinct(TrackingEvent.visitor_id))).scalar()
    sessions = page_query.with_entities(func.count(func.distinct(TrackingEvent.session_id))).scalar()
    day = func.date(TrackingEvent.created_at + timedelta(hours=8)) if db.bind.dialect.name == "postgresql" else func.date(TrackingEvent.created_at, "+8 hours")
    trend_rows = page_query.with_entities(day, func.count(), func.count(func.distinct(TrackingEvent.visitor_id))).group_by(day).all()
    by_day = {str(date): {"pv": pv, "uv": uv} for date, pv, uv in trend_rows}
    trend = [{"date": str(period.start_date + timedelta(days=offset)), **by_day.get(str(period.start_date + timedelta(days=offset)), {"pv": 0, "uv": 0})}
             for offset in range((period.end_date - period.start_date).days + 1)]
    pages = [{"path": path, "pv": pv, "uv": uv} for path, pv, uv in page_query.with_entities(TrackingEvent.path, func.count(), func.count(func.distinct(TrackingEvent.visitor_id))).group_by(TrackingEvent.path).order_by(func.count().desc()).limit(20).all()]
    goods_rows = query.filter(TrackingEvent.goods_id.is_not(None)).with_entities(TrackingEvent.goods_id, TrackingEvent.event_type, func.count()).group_by(TrackingEvent.goods_id, TrackingEvent.event_type).all()
    products = {}
    for identifier, kind, count in goods_rows:
        products.setdefault(identifier, {"goods_id": identifier, "goods_impression": 0, "goods_click": 0, "goods_view": 0, "add_to_cart": 0})
        products[identifier][kind] = count
    ranked = sorted(products.values(), key=lambda row: (row["goods_view"], row["goods_click"], row["goods_impression"]), reverse=True)[:20]
    names = dict(db.query(Goods.id, Goods.name).filter(Goods.id.in_([row["goods_id"] for row in ranked])).all()) if ranked else {}
    for row in ranked:
        row["name"] = names.get(row["goods_id"], "商品已删除")
    rows = query.filter(TrackingEvent.event_type.in_(["page_view", "goods_view", "add_to_cart", "checkout_view", "order_created"])).with_entities(TrackingEvent.session_id, TrackingEvent.event_type, func.min(TrackingEvent.created_at)).group_by(TrackingEvent.session_id, TrackingEvent.event_type).all()
    journeys = {}
    for session, kind, created in rows:
        journeys.setdefault(session, {})[kind] = created
    stages = []
    active = {session: times["page_view"] for session, times in journeys.items() if "page_view" in times}
    for kind in ["page_view", "goods_view", "add_to_cart", "checkout_view", "order_created"]:
        eligible = {session: times for session, times in active.items()}
        if kind != "page_view":
            active = {session: journeys[session][kind] for session, previous in eligible.items()
                      if kind in journeys[session] and journeys[session][kind] >= previous}
        stages.append({"event_type": kind, "label": EVENT_LABELS[kind], "sessions": len(active),
                       "rate": round(len(active) * 100 / len(eligible), 2) if eligible else None})
    return {"period": period.model_dump(mode="json"), "pv": counts.get("page_view", {}).get("count", 0),
            "uv": visitors, "sessions": sessions, "metrics": metrics, "trend": trend, "pages": pages, "goods": ranked,
            "funnel": stages, "definitions": [
                "按服务端接收时间、北京时间自然日统计。埋点上线前无历史浏览数据；页面查询后点击刷新更新。",
                "UV按匿名浏览器ID去重，会话按浏览器标签页ID去重；清理存储或换浏览器会重新计数，不等于真实人数。",
                "商品卡片至少一半进入视口才记曝光，每次路由访问每个卡片记一次；详情成功加载才记浏览。",
                "成功加购与下单仅来自携带访问标识的商城标准接口和导购确认下单接口的服务端成功结果；不代表支付成功。",
                "漏斗按同一标签页会话、期间首次事件依次发生筛选；先加购后浏览、跨标签页及跨期路径不进入完整漏斗。",
                "客户端行为可能受断网、拦截或伪造影响，仅供运营参考；未采集搜索原文、手机号、地址、聊天内容、IP或令牌。"]}
