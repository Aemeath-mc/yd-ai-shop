from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func

from app.models.categories import Category
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.support import SupportMessage, SupportSession
from app.models.user import AppUser
from app.schemas.analytics import AnalysisPeriod


VALID_STATUSES = (1, 2, 3, 7)
DEFINITIONS = [
    "日期按北京时间自然日选择，默认最近七个完整自然日；对比期为紧邻的等长前一期。选择今天时包含未结束自然日。",
    "交易、商品及购买用户按订单创建时间归属；有效订单仅含当前待发货、待收货、已完成、待评价状态，历史结果会随订单状态变化。",
    "有效销售额为有效订单pay_amount之和；客单价=有效销售额/有效订单数。不是按支付发生日统计的收款流水或利润。",
    "取消、退款中、已退款均为所选下单区间的当前订单状态；已退款订单金额不是期间实际退款流水，不支持部分退款核算。",
    "商品金额采用有效订单明细subtotal，未分摊运费和订单级调整，与有效销售额不保证相等；分类按商品当前分类归属。",
    "新购买用户：首次有效下单落在本期；老购买用户：首次有效下单早于本期；复购用户：本期至少两笔有效订单，占本期购买用户比例。",
    "客服会话按UTC存储时间换算北京时间筛选；转人工/接入由真实系统消息识别，等待时长仅计算已完成接入的样本，不含仍排队会话。",
    "商品库存为查询时SKU快照，低库存参考阈值为五件；未配置或非法库存显示未知，不当作零。",
]
LIMITATIONS = [
    "访问与转化另见前台埋点页签，采用匿名标签页顺序事件，不能跨设备归因或等同真实购买人数。",
    "缺少商品成本和完整退款流水，无法计算利润或实际期间退款额。",
    "订单和用户时间字段沿用现有商城本地北京时间约定，客服时间字段为UTC；历史时间来源混杂可能影响跨日边界。",
    "统计为关联现象，不能仅凭销售变化认定因果；测试或教学数据也会纳入真实数据库统计。",
]


def money(value):
    return str(Decimal(value or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def bounds(period):
    start = datetime.combine(period.start_date, datetime.min.time())
    end = datetime.combine(period.end_date + timedelta(days=1), datetime.min.time())
    return start, end


def previous_period(period):
    days = (period.end_date - period.start_date).days + 1
    return AnalysisPeriod(start_date=period.start_date - timedelta(days=days), end_date=period.start_date - timedelta(days=1))


def percentage(numerator, denominator):
    if denominator is None:
        return None
    denominator = Decimal(str(denominator))
    if denominator == 0:
        return None
    return money(Decimal(str(numerator)) * 100 / denominator)


def metric(identifier, label, current, previous=None, unit="笔", comparison=True):
    return {"id": identifier, "label": label, "value": str(current) if current is not None else None,
            "previous": str(previous) if previous is not None else None, "unit": unit,
            "change_pct": percentage(Decimal(current) - Decimal(previous), previous)
            if comparison and current is not None and previous is not None else None}


def trade_period(db, period):
    start, end = bounds(period)
    grouped = db.query(Order.status, func.count(Order.id), func.coalesce(func.sum(Order.pay_amount), 0)).filter(
        Order.create_time >= start, Order.create_time < end).group_by(Order.status).all()
    status = {code: (count, amount) for code, count, amount in grouped}
    count = sum(status.get(code, (0, 0))[0] for code in VALID_STATUSES)
    amount = sum((Decimal(status.get(code, (0, 0))[1]) for code in VALID_STATUSES), Decimal(0))
    return {"sales": money(amount), "orders": count, "average": money(amount / count) if count else None,
            "all_orders": sum(item[0] for item in status.values()), "cancelled": status.get(4, (0, 0))[0],
            "refunding": status.get(5, (0, 0))[0], "refunded": status.get(6, (0, 0))[0],
            "refunded_amount": money(status.get(6, (0, 0))[1]), "pending_payment": status.get(0, (0, 0))[0]}


def trade_metrics(db, period):
    current, previous = trade_period(db, period), trade_period(db, previous_period(period))
    labels = {"sales": ("有效销售额（下单归属）", "元"), "orders": ("有效订单", "笔"), "average": ("有效客单价", "元"),
              "all_orders": ("创建订单总数", "笔"), "cancelled": ("当前已取消订单", "笔"),
              "refunding": ("当前退款中订单", "笔"), "refunded": ("当前已退款订单", "笔"),
              "refunded_amount": ("已退款订单金额（状态口径）", "元"), "pending_payment": ("当前待付款订单", "笔")}
    start, end = bounds(period)
    rows = db.query(func.date(Order.create_time), func.sum(Order.pay_amount), func.count(Order.id)).filter(
        Order.create_time >= start, Order.create_time < end, Order.status.in_(VALID_STATUSES)).group_by(func.date(Order.create_time)).all()
    grouped = {str(day): (amount, count) for day, amount, count in rows}
    trend = []
    for offset in range((period.end_date - period.start_date).days + 1):
        day = str(period.start_date + timedelta(days=offset))
        amount, count = grouped.get(day, (0, 0))
        trend.append({"date": day, "sales": money(amount), "orders": count})
    return {"metrics": [metric("trade." + key, label, current[key], previous[key], unit) for key, (label, unit) in labels.items()],
            "trend": trend}


def product_metrics(db, period):
    start, end = bounds(period)
    goods_id = func.coalesce(OrderItem.goods_id, OrderItem.product_id)
    totals = db.query(goods_id, func.sum(OrderItem.quantity), func.sum(OrderItem.subtotal), func.max(OrderItem.product_name)).join(
        Order, Order.id == OrderItem.order_id).filter(Order.create_time >= start, Order.create_time < end,
                                                    Order.status.in_(VALID_STATUSES)).group_by(goods_id).all()
    goods_rows = db.query(Goods.id, Goods.name, Goods.category_id, Goods.skus, Goods.is_on_shelf).order_by(Goods.id).limit(5001).all()
    truncated = len(goods_rows) > 5000
    goods_rows = goods_rows[:5000]
    names = {row.id: row for row in goods_rows}
    categories = dict(db.query(Category.id, Category.name).all())
    ranking, category_totals = [], defaultdict(lambda: {"quantity": 0, "amount": Decimal(0)})
    sold_ids = set()
    for identifier, quantity, amount, snapshot_name in totals:
        row = names.get(identifier)
        category = categories.get(row.category_id, "未归类") if row else "未归类（商品不在快照内）"
        key = str(identifier) if identifier is not None else "deleted"
        sold_ids.add(identifier)
        ranking.append({"id": "product.goods." + key, "name": snapshot_name or "历史商品", "goods_id": identifier,
                        "quantity": int(quantity or 0), "amount": money(amount), "category": category})
        category_totals[category]["quantity"] += int(quantity or 0)
        category_totals[category]["amount"] += Decimal(amount or 0)
    ranking.sort(key=lambda row: (-Decimal(row["amount"]), str(row["goods_id"])))
    zero_sales, inventory, unknown_stock = [], [], 0
    sku_count, low_count = 0, 0
    for row in goods_rows:
        if not row.is_on_shelf:
            continue
        if row.id not in sold_ids:
            zero_sales.append({"id": f"product.zero.{row.id}", "goods_id": row.id, "name": row.name})
        if not isinstance(row.skus, list) or not row.skus:
            unknown_stock += 1
            continue
        for ordinal, sku in enumerate(row.skus):
            if not isinstance(sku, dict):
                unknown_stock += 1
                continue
            stock = sku.get("stock")
            if isinstance(stock, bool) or not isinstance(stock, int) or stock < 0:
                unknown_stock += 1
                continue
            sku_count += 1
            if stock < 5:
                low_count += 1
                inventory.append({"id": f"product.stock.{row.id}.{ordinal}", "name": row.name,
                                  "spec": str(sku.get("spec", "默认规格"))[:300], "stock": stock})
    category_rows = [{"id": f"product.category.{index}", "name": name, "quantity": values["quantity"], "amount": money(values["amount"])}
                     for index, (name, values) in enumerate(sorted(category_totals.items(), key=lambda item: -item[1]["amount"]))]
    return {"metrics": [metric("product.sold_goods", "期间有有效销售的商品", len(totals), unit="种", comparison=False),
                         metric("product.zero_goods", "当前上架但期间无有效销量商品", len(zero_sales), unit="种", comparison=False),
                         metric("product.low_stock", "当前低库存规格（少于五件）", low_count, unit="项", comparison=False),
                         metric("product.unknown_stock", "当前库存未知项", unknown_stock, unit="项", comparison=False)],
            "top_goods": ranking[:10], "low_goods": sorted(ranking, key=lambda row: (row["quantity"], row["goods_id"] or 0))[:10],
            "categories": category_rows[:10], "zero_goods": zero_sales[:10],
            "low_stock": sorted(inventory, key=lambda row: row["stock"])[:10],
            "warnings": ["库存及无销量商品快照最多读取五千种商品，当前已截断，不能代表全商城。"] if truncated else []}


def customer_period(db, period):
    start, end = bounds(period)
    buyers = dict(db.query(Order.user_id, func.count(Order.id)).filter(Order.user_id.is_not(None), Order.status.in_(VALID_STATUSES),
                  Order.create_time >= start, Order.create_time < end).group_by(Order.user_id).all())
    previous_buyers = {identifier for (identifier,) in db.query(Order.user_id).filter(Order.user_id.is_not(None),
                      Order.status.in_(VALID_STATUSES), Order.create_time < start).distinct().all()}
    new_buyers = sum(identifier not in previous_buyers for identifier in buyers)
    repeat = sum(count >= 2 for count in buyers.values())
    registered = db.query(AppUser).filter(AppUser.create_time >= start, AppUser.create_time < end).count()
    utc_start, utc_end = start - timedelta(hours=8), end - timedelta(hours=8)
    sessions = db.query(SupportSession.id).filter(SupportSession.created_at >= utc_start, SupportSession.created_at < utc_end).subquery()
    total_sessions = db.query(func.count()).select_from(sessions).scalar()
    transfers = db.query(SupportMessage.session_id, SupportMessage.created_at, SupportMessage.content).filter(
        SupportMessage.session_id.in_(db.query(sessions.c.id)), SupportMessage.sender_type == "system",
        SupportMessage.content.in_(["已为您转接人工客服，请稍候。您可继续留言，坐席接入后会看到。", "客服已接入，您可以直接对话。"])
    ).order_by(SupportMessage.session_id, SupportMessage.seq).all()
    waiting, accepted = {}, set()
    waits = []
    for identifier, created, content in transfers:
        if content.startswith("已为您转接"):
            waiting.setdefault(identifier, created)
        elif identifier in waiting and identifier not in accepted:
            accepted.add(identifier)
            waits.append(max(0, (created - waiting[identifier]).total_seconds()))
    return {"registered": registered, "buyers": len(buyers), "new_buyers": new_buyers, "old_buyers": len(buyers) - new_buyers,
            "repeat_buyers": repeat, "repeat_rate": percentage(repeat, len(buyers)), "sessions": total_sessions,
            "handoffs": len(waiting), "accepted": len(accepted), "waiting_seconds": money(sum(waits) / len(waits)) if waits else None}


def customer_metrics(db, period):
    current, previous = customer_period(db, period), customer_period(db, previous_period(period))
    labels = {"registered": ("注册用户", "人"), "buyers": ("有效购买用户", "人"), "new_buyers": ("新购买用户", "人"),
              "old_buyers": ("老购买用户", "人"), "repeat_buyers": ("期间复购用户", "人"), "repeat_rate": ("期间复购用户占比", "%"),
              "sessions": ("新建客服会话", "次"), "handoffs": ("请求人工的会话", "次"), "accepted": ("已接入人工的会话", "次"),
              "waiting_seconds": ("已接入样本平均等待", "秒")}
    return {"metrics": [metric("customer_service." + key, label, current[key], previous[key], unit) for key, (label, unit) in labels.items()],
            "limitations": ["缺少经审核的问题分类标签，首版不把用户原始对话发给分析模型，也不自动认定常见咨询原因。"]}


def snapshot(db, period):
    return {"period": period.model_dump(mode="json"), "comparison_period": previous_period(period).model_dump(mode="json"),
            "generated_at": datetime.now(timezone.utc).isoformat(), "timezone": "Asia/Shanghai",
            "definitions": DEFINITIONS, "limitations": LIMITATIONS,
            "domains": {"trade": trade_metrics(db, period), "product": product_metrics(db, period),
                        "customer_service": customer_metrics(db, period)}}
