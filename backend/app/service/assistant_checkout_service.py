import hashlib
import json
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlparse

from fastapi import HTTPException

from app.models.address import Address
from app.models.assistant import AssistantCheckoutDraft, AssistantSession
from app.models.cart import Cart
from app.models.goods import Goods
from app.models.user import AppUser
from app.service.address_service import AddressService
from app.service.cart_service import CartService
from app.service.storefront_goods_service import get_goods_detail, matching_skus
from app.service.storefront_order_service import StorefrontOrderService
from app.utils.assistant_config import GUIDE_DRAFT_TTL_SECONDS
from app.utils.config import ALIPAY_GATEWAY


def snapshot_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


class AssistantCheckoutService:
    def __init__(self, db):
        self.db = db

    def snapshot(self, user_id, source, items, cart_ids, address_id, payment_method, lock=False):
        if payment_method not in {"balance", "alipay"}:
            raise ValueError("请选择有效支付方式")
        address_query = self.db.query(Address).filter(Address.id == address_id, Address.user_id == user_id)
        address = (address_query.with_for_update() if lock else address_query).populate_existing().first()
        if address is None:
            raise ValueError("请选择本人的有效收货地址")
        address_data = AddressService(self.db).to_out(address)
        cart_snapshot = []
        if source == "cart":
            if items or not cart_ids or len(cart_ids) != len(set(cart_ids)):
                raise ValueError("请选择明确的购物车商品，不能结算空列表")
            cart_query = self.db.query(Cart).filter(Cart.user_id == user_id, Cart.id.in_(cart_ids)).order_by(Cart.id)
            rows = (cart_query.with_for_update() if lock else cart_query).populate_existing().all()
            if len(rows) != len(cart_ids):
                raise ValueError("部分购物车商品不存在，请重新选择")
            cart_snapshot = [{"id": row.id, "goods_id": row.goods_id, "spec": row.spec, "quantity": row.quantity} for row in rows]
            selected_items = cart_snapshot
        elif source == "direct" and items and not cart_ids:
            selected_items = items
        else:
            raise ValueError("购买来源或商品明细无效")
        lines, seen, amount = [], set(), Decimal("0")
        for item in sorted(selected_items, key=lambda value: (value["goods_id"], value["spec"])):
            goods = get_goods_detail(self.db, item["goods_id"])
            if lock:
                goods = self.db.query(Goods).filter(Goods.id == goods.id).populate_existing().with_for_update().one()
                if not goods.is_on_shelf:
                    raise ValueError("商品已下架")
            sku = CartService(self.db).find_sku(goods, item["spec"])
            if not sku or sku not in matching_skus(goods, in_stock=True):
                raise ValueError("商品规格不存在或暂无库存")
            quantity = item["quantity"]
            if not isinstance(quantity, int) or not 1 <= quantity <= 999 or quantity > int(sku.get("stock", 0)):
                raise ValueError("购买数量无效或库存不足")
            spec = CartService.normalize(sku.get("spec", ""))
            identity = (goods.id, spec)
            if identity in seen:
                raise ValueError("同一规格请合并数量后购买")
            seen.add(identity)
            price = Decimal(str(sku["price"])).quantize(Decimal("0.01"))
            subtotal = price * quantity
            amount += subtotal
            lines.append({"goods_id": goods.id, "name": goods.name, "cover_url": goods.cover_url,
                          "spec": spec, "quantity": quantity, "unit_price": str(price), "subtotal": str(subtotal)})
        receiver = {key: address_data.get(key) for key in ["id", "receiver_name", "phone", "province_id", "city_id",
                    "district_id", "detail", "full_address", "city_name"]}
        return {"source": source, "items": lines, "cart_ids": sorted(cart_ids), "cart_snapshot": cart_snapshot,
                "address": receiver, "payment_method": payment_method, "amount": str(amount.quantize(Decimal("0.01")))}

    def prepare(self, session, source, items, cart_ids, address_id, payment_method, draft_id=None):
        data = self.snapshot(session.user_id, source, items, cart_ids, address_id, payment_method)
        version = 1
        if draft_id:
            previous = self.own(draft_id, session.user_id, session.id)
            if previous.status == "confirmed":
                raise ValueError("该草稿已经生成订单，请重新准备")
            version = previous.version + 1
            previous.status = "invalid"
        self.db.query(AssistantCheckoutDraft).filter(
            AssistantCheckoutDraft.session_id == session.id, AssistantCheckoutDraft.status == "ready"
        ).update({"status": "invalid"}, synchronize_session=False)
        draft = AssistantCheckoutDraft(id=secrets.token_urlsafe(24), session_id=session.id, user_id=session.user_id,
                                      version=version, snapshot=data,
                                      expires_at=datetime.utcnow() + timedelta(seconds=GUIDE_DRAFT_TTL_SECONDS))
        self.db.add(draft)
        self.db.flush()
        return self.to_out(draft)

    def own(self, draft_id, user_id, session_id=None, lock=False):
        query = self.db.query(AssistantCheckoutDraft).filter(AssistantCheckoutDraft.id == draft_id,
                                                            AssistantCheckoutDraft.user_id == user_id)
        if session_id:
            query = query.filter(AssistantCheckoutDraft.session_id == session_id)
        draft = (query.with_for_update() if lock else query).populate_existing().first()
        if draft is None:
            raise HTTPException(404, "待确认订单不存在")
        return draft

    def confirm(self, draft_id, user_id, version):
        self.db.query(AppUser).filter(AppUser.id == user_id, AppUser.enabled.is_(True)).with_for_update().one()
        preview = self.own(draft_id, user_id)
        session = self.db.query(AssistantSession).filter(AssistantSession.id == preview.session_id).with_for_update().first()
        draft = self.own(draft_id, user_id, lock=True)
        if draft.version != version:
            raise HTTPException(409, "确认卡版本已更新，请重新准备")
        if draft.status == "confirmed":
            return self.payment_result(user_id, draft.order_id)
        if draft.status != "ready" or draft.expires_at <= datetime.utcnow() or not session or session.expires_at <= datetime.utcnow():
            raise HTTPException(409, "确认卡已失效，请重新准备")
        if session.running_request and session.busy_until and session.busy_until > datetime.utcnow():
            raise HTTPException(409, "正在更新确认卡，请稍后重新确认")
        data = draft.snapshot
        try:
            latest = self.snapshot(user_id, data["source"], data["items"] if data["source"] == "direct" else [],
                                   data["cart_ids"], data["address"]["id"], data["payment_method"], lock=True)
        except (ValueError, HTTPException) as error:
            draft.status = "invalid"
            self.db.commit()
            raise HTTPException(409, "商品或地址发生变化，请重新准备确认卡") from error
        if snapshot_hash(latest) != snapshot_hash(data):
            draft.status = "invalid"
            self.db.commit()
            raise HTTPException(409, "价格、地址或商品明细发生变化，请重新准备并确认")
        order_data = SimpleNamespace(address_id=data["address"]["id"], cart_ids=data["cart_ids"], payment_method=data["payment_method"])
        direct_items = [{key: item[key] for key in ("goods_id", "spec", "quantity")} for item in data["items"]] if data["source"] == "direct" else None
        order = StorefrontOrderService(self.db).create(user_id, order_data, direct_items=direct_items, commit=False)
        draft.status = "confirmed"
        draft.order_id = order["id"]
        self.db.commit()
        return self.payment_result(user_id, order["id"])

    def payment_result(self, user_id, order_id):
        orders = StorefrontOrderService(self.db)
        order = orders.get(user_id, order_id)
        result = {"order": order, "order_url": f"/user/orders/{order_id}", "pay_url": None}
        if order["status"] == "pending_payment":
            try:
                pay_url = orders.pay_alipay(user_id, order_id)["pay_url"]
                parsed = urlparse(pay_url)
                gateway = urlparse(ALIPAY_GATEWAY)
                if parsed.scheme != "https" or parsed.hostname != gateway.hostname:
                    raise RuntimeError("支付跳转地址校验失败")
                result["pay_url"] = pay_url
            except (ValueError, RuntimeError):
                result["payment_error"] = "订单已创建，暂时无法打开支付页面，请从订单页继续付款"
        return result

    @staticmethod
    def to_out(draft):
        status = draft.status
        if status == "ready" and draft.expires_at <= datetime.utcnow():
            status = "expired"
        return {"draft_id": draft.id, "version": draft.version, "status": status, "order_id": draft.order_id,
                "expires_at": draft.expires_at.isoformat() + "Z", **draft.snapshot}
