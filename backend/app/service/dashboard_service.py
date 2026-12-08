from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func

from app.models.order import Order
from app.models.user import AppUser


def overview(db):
    today = datetime.now(timezone(timedelta(hours=8))).date()
    start = datetime.combine(today, datetime.min.time())
    query = db.query(Order).filter(Order.status.in_((1, 2, 3, 7)))

    def totals(filtered):
        amount, count = filtered.with_entities(func.coalesce(func.sum(Order.pay_amount), 0), func.count(Order.id)).one()
        return amount, count

    total_gmv, total_orders = totals(query)
    today_gmv, today_orders = totals(query.filter(Order.create_time >= start, Order.create_time < start + timedelta(days=1)))
    first_day = start - timedelta(days=6)
    grouped = dict(query.filter(Order.create_time >= first_day, Order.create_time < start + timedelta(days=1)).with_entities(func.date(Order.create_time), func.sum(Order.pay_amount)).group_by(func.date(Order.create_time)).all())
    return {"today_gmv": today_gmv, "total_gmv": total_gmv, "today_orders": today_orders,
            "total_orders": total_orders, "user_count": db.query(AppUser).count(),
            "pending_ship_orders": db.query(Order).filter(Order.status == 1).count(),
            "sales_last_7_days": [{"date": (first_day + timedelta(days=offset)).date(),
                "amount": grouped.get((first_day + timedelta(days=offset)).date(), Decimal("0"))} for offset in range(7)]}
