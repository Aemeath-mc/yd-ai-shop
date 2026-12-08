import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

from sqlalchemy.orm.attributes import flag_modified

from app.models.address import Address
from app.models.balance_log import BalanceLog
from app.models.cart import Cart
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.review import GoodsReview
from app.models.user import AppUser
from app.service.alipay_service import build_pay_url, query_trade, verify_return
from app.service.cart_service import CartService


STATUS = {0: "pending_payment", 1: "pending_ship", 2: "pending_receive", 3: "completed", 4: "cancelled", 5: "refunding", 6: "refunded", 7: "pending_review"}


class StorefrontOrderService:
    def __init__(self, db):
        self.db = db

    def list(self, user_id, status=None):
        query = self.db.query(Order).filter(Order.user_id == user_id)
        if status:
            code = next((key for key, value in STATUS.items() if value == status), None)
            if code is None:
                raise ValueError("订单状态无效")
            query = query.filter(Order.status == code)
        orders = query.order_by(Order.create_time.desc(), Order.id.desc()).all()
        return {"items": [self.to_out(order) for order in orders]}

    def get(self, user_id, order_id):
        order = self.own(user_id, order_id)
        return self.to_out(order)

    def create(self, user_id, data, *, direct_items=None, commit=True):
        user = self.db.query(AppUser).filter(AppUser.id == user_id).populate_existing().with_for_update().first()
        address = self.db.query(Address).filter(Address.id == data.address_id, Address.user_id == user_id).first()
        if not user or not address:
            raise ValueError("用户或收货地址不存在")
        if direct_items is not None:
            cart_rows = [SimpleNamespace(id=None, **item) for item in direct_items]
        else:
            query = self.db.query(Cart).filter(Cart.user_id == user_id).with_for_update()
            if data.cart_ids:
                cart_rows = query.filter(Cart.id.in_(list(dict.fromkeys(data.cart_ids)))).all()
                if len(cart_rows) != len(set(data.cart_ids)):
                    raise ValueError("部分购物车商品不存在，请刷新后重试")
            else:
                cart_rows = query.order_by(Cart.id.desc()).all()
        if not cart_rows:
            raise ValueError("购物车为空")
        goods_map = {goods.id: goods for goods in self.db.query(Goods).filter(Goods.id.in_([row.goods_id for row in cart_rows])).with_for_update().all()}
        cart_service = CartService(self.db)
        lines, amount = [], Decimal("0")
        for row in cart_rows:
            goods = goods_map.get(row.goods_id)
            sku = cart_service.find_sku(goods, row.spec) if goods else None
            if not goods or not goods.is_on_shelf or not sku:
                raise ValueError("购物车存在无效商品或规格")
            stock = int(sku.get("stock") or 0)
            if row.quantity > stock:
                raise ValueError(f"{goods.name} 库存不足")
            price = Decimal(str(sku.get("price") or 0))
            lines.append((row, goods, sku, price)); amount += price * row.quantity
        amount = amount.quantize(Decimal("0.01"))
        if data.payment_method == "balance" and (user.balance or Decimal("0")) < amount:
            raise ValueError("余额不足")
        for row, goods, sku, price in lines:
            sku["stock"] = int(sku.get("stock") or 0) - row.quantity
            goods.skus = goods.skus; flag_modified(goods, "skus")
            goods.sales = (goods.sales or 0) + row.quantity
        province = self.db.get(__import__("app.models.regions", fromlist=["Region"]).Region, address.province_id)
        city = self.db.get(__import__("app.models.regions", fromlist=["Region"]).Region, address.city_id)
        district = self.db.get(__import__("app.models.regions", fromlist=["Region"]).Region, address.district_id) if address.district_id else None
        names = [item.name for item in (province, city, district) if item]
        snapshot = "".join(dict.fromkeys(names)) + address.detail
        order = Order(order_no=self.new_order_no(), user_id=user_id, total_amount=amount, pay_amount=amount,
                      freight=0, status=1 if data.payment_method == "balance" else 0,
                      pay_type=data.payment_method if data.payment_method == "balance" else None,
                      receiver_name=address.receiver_name, receiver_phone=address.phone,
                      receiver_province=province.name if province else None, receiver_city=city.name if city else None,
                      receiver_district=district.name if district else None, receiver_address=address.detail)
        if data.payment_method == "balance":
            user.balance = (user.balance or Decimal("0")) - amount
            order.pay_time = datetime.now()
        self.db.add(order); self.db.flush()
        if data.payment_method == "balance":
            self.db.add(BalanceLog(user_id=user_id, type="pay", amount=-amount, balance_after=user.balance, related_id=order.id))
        for row, goods, sku, price in lines:
            self.db.add(OrderItem(order_id=order.id, goods_id=goods.id, product_name=goods.name,
                                  product_cover=goods.cover_url, spec=row.spec, price=price,
                                  quantity=row.quantity, subtotal=price * row.quantity))
            if row.id is not None:
                self.db.delete(row)
        self.db.flush()
        if commit:
            self.db.commit(); self.db.refresh(order)
        return self.to_out(order)

    def pay_balance(self, user_id, order_id):
        order = self.own(user_id, order_id, lock=True)
        if order.status != 0:
            raise ValueError("仅待付款订单可支付")
        user = self.db.query(AppUser).filter(AppUser.id == user_id).populate_existing().with_for_update().first()
        if (user.balance or Decimal("0")) < order.pay_amount:
            raise ValueError("余额不足")
        user.balance -= order.pay_amount; order.status = 1; order.pay_type = "balance"; order.pay_time = datetime.now()
        self.db.add(BalanceLog(user_id=user_id, type="pay", amount=-order.pay_amount, balance_after=user.balance, related_id=order.id))
        self.db.commit(); self.db.refresh(order)
        return self.to_out(order)

    def pay_alipay(self, user_id, order_id):
        order = self.own(user_id, order_id)
        if order.status != 0:
            raise ValueError("仅待付款订单可支付")
        if not order.pay_amount.is_finite() or order.pay_amount <= 0:
            raise ValueError("订单支付金额必须大于零")
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        subject = items[0].product_name if items else order.order_no
        return {"pay_url": build_pay_url(order.order_no, f"{order.pay_amount:.2f}", subject)}

    def cancel(self, user_id, order_id):
        order = self.own(user_id, order_id, lock=True)
        if order.status != 0:
            raise ValueError("仅待付款订单可取消")
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        goods_rows = self.db.query(Goods).filter(Goods.id.in_([item.goods_id for item in items])).with_for_update().all()
        goods_map = {goods.id: goods for goods in goods_rows}
        for item in items:
            goods = goods_map.get(item.goods_id)
            sku = CartService(self.db).find_sku(goods, item.spec)
            if sku:
                sku["stock"] = int(sku.get("stock") or 0) + item.quantity
                flag_modified(goods, "skus")
                goods.sales = max(0, (goods.sales or 0) - item.quantity)
        order.status = 4
        order.update_time = datetime.now()
        self.db.commit()
        return self.to_out(order)

    def receive(self, user_id, order_id):
        order = self.own(user_id, order_id, lock=True)
        if order.status != 2:
            raise ValueError("仅待收货订单可确认收货")
        order.status = 7
        order.finish_time = order.update_time = datetime.now()
        self.db.commit()
        return self.to_out(order)

    def review(self, user_id, order_id, data):
        order = self.own(user_id, order_id, lock=True)
        if order.status != 7:
            raise ValueError("仅待评价订单可评价，请勿重复提交")
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        selected = {item.order_item_id: item for item in data.items}
        if len(selected) != len(data.items) or set(selected) != {item.id for item in items}:
            raise ValueError("请为订单中的每件商品分别提交一次评价")
        if self.db.query(GoodsReview.id).filter(GoodsReview.order_id == order.id).first():
            raise ValueError("该订单已评价")
        user = self.db.get(AppUser, user_id)
        for item in items:
            review = selected[item.id]
            self.db.add(GoodsReview(order_id=order.id, order_item_id=item.id, goods_id=item.goods_id,
                                    user_id=user_id, nickname=user.nickname or user.username, avatar=user.avatar,
                                    spec=item.spec, rating=review.rating, content=review.content))
        order.status = 3
        order.update_time = datetime.now()
        self.db.commit()
        return self.to_out(order)

    def complete_alipay(self, params):
        if not verify_return(params):
            return False
        order_no = params.get("out_trade_no")
        order = self.db.query(Order).filter(Order.order_no == order_no).first()
        if not order:
            return False
        if order.status != 0:
            return order.pay_type == "alipay" and order.status in (1, 2, 3, 7)
        payment = params
        if not params.get("trade_status"):
            try:
                payment = query_trade(order_no)
            except RuntimeError:
                return False
        if payment.get("trade_status") != "TRADE_SUCCESS":
            return False
        order = (self.db.query(Order).filter(Order.order_no == order_no)
                 .populate_existing().with_for_update().first())
        if not order or order.status != 0:
            return bool(order and order.pay_type == "alipay" and order.status in (1, 2, 3, 7))
        try:
            amount = Decimal(str(payment.get("total_amount", "0")))
            if not amount.is_finite() or amount != order.pay_amount:
                return False
        except (InvalidOperation, ValueError):
            return False
        order.status = 1; order.pay_type = "alipay"; order.pay_time = datetime.now(); self.db.commit()
        return True

    def own(self, user_id, order_id, lock=False):
        query = self.db.query(Order).filter(Order.user_id == user_id, Order.id == order_id)
        if lock: query = query.with_for_update()
        order = query.first()
        if not order: raise ValueError("订单不存在")
        return order

    def to_out(self, order):
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).order_by(OrderItem.id).all()
        return {"id": order.id, "order_no": order.order_no, "amount": order.pay_amount, "status": STATUS.get(order.status, "unknown"),
                "payment_method": order.pay_type, "receiver_name": order.receiver_name, "receiver_phone": order.receiver_phone,
                "paid_at": order.pay_time, "shipped_at": order.ship_time, "received_at": order.finish_time,
                "address": "".join(part or "" for part in [order.receiver_province, order.receiver_city, order.receiver_district, order.receiver_address]),
                "created_at": order.create_time, "items": [{"id": item.id, "goods_id": item.goods_id,
                "name": item.product_name, "cover_url": item.product_cover, "spec": item.spec,
                "unit_price": item.price, "quantity": item.quantity} for item in items]}

    @staticmethod
    def new_order_no():
        return datetime.now().strftime("YD%Y%m%d%H%M%S") + f"{secrets.randbelow(1000000):06d}"
