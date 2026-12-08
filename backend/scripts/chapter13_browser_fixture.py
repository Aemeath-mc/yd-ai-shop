import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import SessionLocal
from app.models.address import Address
from app.models.balance_log import BalanceLog
from app.models.cart import Cart
from app.models.favorite import Favorite
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.review import GoodsReview
from app.models.user import AppUser


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "reset", "cleanup"])
    parser.add_argument("username")
    args = parser.parse_args()
    if not args.username.startswith("chapter13_ui_"):
        raise SystemExit("仅允许操作 chapter13_ui_ 开头的临时验收账号")
    with SessionLocal() as db:
        user = db.query(AppUser).filter(AppUser.username == args.username).one()
        orders = db.query(Order).filter(Order.user_id == user.id)
        if args.action == "reset":
            if any(not order.order_no.startswith("CH13UI") for order in orders):
                raise SystemExit("账号包含非验收快照订单，拒绝重置")
            db.query(GoodsReview).filter(GoodsReview.user_id == user.id).delete(synchronize_session=False)
            orders.update({"status": 7}, synchronize_session=False)
            db.commit()
            print("临时验收快照已恢复待评价")
            return
        if args.action == "cleanup":
            if any(not order.order_no.startswith("CH13UI") for order in orders):
                raise SystemExit("账号包含非验收快照订单，拒绝清理")
            order_ids = [order.id for order in orders]
            db.query(GoodsReview).filter(GoodsReview.user_id == user.id).delete(synchronize_session=False)
            db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).delete(synchronize_session=False)
            orders.delete(synchronize_session=False)
            for model in (Address, BalanceLog, Cart, Favorite):
                db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
            db.delete(user)
            db.commit()
            print("临时账号及其验收数据已清理，既有用户和商品库存未修改")
            return
        if orders.first():
            raise SystemExit("临时账号已有订单，避免重复准备")
        goods_rows = db.query(Goods).filter(Goods.is_on_shelf.is_(True)).order_by(Goods.id).limit(2).all()
        amount = sum(goods.min_price for goods in goods_rows)
        order = Order(order_no=datetime.now().strftime("CH13UI%Y%m%d%H%M%S"), user_id=user.id,
                      total_amount=amount, pay_amount=amount, status=2, pay_type="balance",
                      receiver_name="界面验收", receiver_phone="13800138000", receiver_address="临时界面验收地址",
                      pay_time=datetime.now(), ship_time=datetime.now(), remark="第12/13项临时界面验收订单快照")
        db.add(order)
        db.flush()
        for goods in goods_rows:
            sku = goods.skus[0]
            db.add(OrderItem(order_id=order.id, goods_id=goods.id, product_name=goods.name,
                             product_cover=goods.cover_url, spec=sku["spec"], price=sku["price"],
                             quantity=1, subtotal=sku["price"]))
        db.commit()
        print({"user_id": user.id, "order_id": order.id, "goods_ids": [goods.id for goods in goods_rows]})


if __name__ == "__main__":
    main()
