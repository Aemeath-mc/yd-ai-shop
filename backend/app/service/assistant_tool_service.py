import copy
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError

from app.models.assistant import AssistantCheckoutDraft, AssistantOperation, AssistantSession
from app.models.categories import Category
from app.models.user import AppUser
from app.schemas.assistant import GuideItem
from app.schemas.cart import CartCreateIn
from app.schemas.storefront_goods import StorefrontGoodsOut
from app.service.address_service import AddressService
from app.service.assistant_checkout_service import AssistantCheckoutService, snapshot_hash
from app.service.assistant_kb_service import search_knowledge
from app.service.cart_service import CartService
from app.service.tracking_service import record_success
from app.service.storefront_goods_service import get_goods_detail, list_goods, matching_skus
from app.utils.assistant_config import GUIDE_MAX_TOOL_CALLS, GUIDE_RUN_TIMEOUT_SECONDS


def public_addresses(addresses):
    return [{"index": index + 1, "address_id": item["id"], "city": item["city_name"],
             "is_default": item["is_default"],
             "label": f"{item['receiver_name'][:1]}** · {item['phone'][:3]}****{item['phone'][-4:]} · {item['city_name']}"}
            for index, item in enumerate(addresses)]


def ordinal_number(message):
    match = re.search(r"第([一二两三四五六七八九十\d]+)(?:个|件|款|条)", message)
    if not match:
        return None
    value = match[1]
    return int(value) if value.isdigit() else {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
                                               "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}.get(value)


@dataclass
class GuideContext:
    session_id: str
    request_id: str
    user_id: int | None
    state: dict
    session_factory: object
    emit: object
    message: str = ""
    action: object = None
    started: float = field(default_factory=time.monotonic)
    calls: int = 0
    results: list = field(default_factory=list)
    mutex: object = field(default_factory=threading.RLock)
    tracking_request: object = None

    def call(self, name, arguments):
        arguments = {key: value for key, value in arguments.items() if key not in {"runtime"}}
        with self.mutex:
            self.calls += 1
            if self.calls > GUIDE_MAX_TOOL_CALLS or time.monotonic() - self.started > GUIDE_RUN_TIMEOUT_SECONDS:
                raise RuntimeError("本轮处理已达上限，请缩小需求后重试")
            try:
                with self.session_factory() as db:
                    session = db.get(AssistantSession, self.session_id)
                    if not session or session.user_id != self.user_id or session.running_request != self.request_id:
                        raise ValueError("会话状态已变化，请刷新")
                    if name in {"add_to_cart", "prepare_checkout", "list_addresses", "get_cart"} and self.user_id is None:
                        result = self.login_required()
                    else:
                        result = getattr(self, name)(db, session, **arguments)
                    session.state = copy.deepcopy(self.state)
                    db.commit()
                result = jsonable_encoder(result)
                self.results.append({"tool": name, "result": result})
                return result
            except (ValueError, HTTPException, ValidationError, InvalidOperation) as error:
                message = error.detail if isinstance(error, HTTPException) else str(error)
                result = {"status": "error", "message": str(message)[:240]}
                self.results.append({"tool": name, "result": result})
                return result

    def event(self, kind, data):
        self.emit(kind, jsonable_encoder(data))

    def login_required(self):
        data = {"login_url": "/login?redirect=%2Fassistant", "message": "请先登录后继续操作"}
        self.event("login_required", data)
        return {"status": "login_required", **data}

    def need_login(self, db, session, reason="checkout"):
        return self.login_required()

    def search_goods(self, db, session, keyword="", category_id=None, min_price=None, max_price=None,
                     filters=None, sort="default", limit=4, change_batch=False):
        if not 1 <= limit <= 6 or len(keyword) > 100 or len(filters or {}) > 10:
            raise ValueError("搜索参数超出范围")
        budgets = []
        for value in (min_price, max_price):
            price = Decimal(str(value)) if value is not None else None
            if price is not None and (not price.is_finite() or price < 0 or price > Decimal("99999999.99")):
                raise ValueError("价格范围无效")
            budgets.append(price)
        if sort not in {"default", "sales", "newest"}:
            raise ValueError("排序方式无效")
        if change_batch:
            criteria = self.state.get("search", {})
            keyword = criteria.get("keyword", keyword)
            category_id = criteria.get("category_id", category_id)
            filters = criteria.get("filters", filters)
            budgets = [Decimal(value) if value is not None else None for value in criteria.get("budgets", budgets)]
            sort = criteria.get("sort", sort)
        else:
            self.state["shown_ids"] = []
            keyword = re.sub(r"^(?:请|帮我|推荐|热销|热门|畅销|新品|的|一些|几款|几件|找|看看)+", "", keyword).strip()
        result = list_goods(db, 1, limit, keyword, category_id, sort, filters,
                            budgets[0], budgets[1], in_stock=True,
                            exclude_goods_ids=self.state.get("shown_ids", []) if change_batch else [], guide_filters=True)
        items = []
        for index, raw in enumerate(result["items"]):
            item = jsonable_encoder(StorefrontGoodsOut.model_validate(raw))
            item.update({"index": index + 1, "goods_id": item["id"], "reason": item.get("subtitle") or "符合当前筛选条件"})
            items.append(item)
        data = {"batch_id": secrets.token_urlsafe(12), "items": items, "total": result["total"]}
        self.state["recommendations"] = data
        self.state["shown_ids"] = list(dict.fromkeys(self.state.get("shown_ids", []) + [item["id"] for item in items]))[-200:]
        self.state["search"] = {"keyword": keyword, "category_id": category_id, "filters": filters,
                                "budgets": [str(value) if value is not None else None for value in budgets], "sort": sort}
        self.event("recommendations", data)
        return {"status": "ok", **data, "message": "商品价格为匹配规格起售价；选定商品后再查询详情"}

    def get_goods_detail(self, db, session, goods_id, spec=None):
        ordinal = ordinal_number(self.message)
        if ordinal and not re.search(r"地址|收货|寄到", self.message):
            candidates = self.state.get("recommendations", {}).get("items", [])
            if not 1 <= ordinal <= len(candidates) or candidates[ordinal - 1]["goods_id"] != goods_id:
                raise ValueError("请按当前推荐列表的编号选择商品")
        goods = get_goods_detail(db, goods_id)
        skus = [{"spec": CartService.normalize(sku.get("spec", "")), "price": str(Decimal(str(sku["price"])).quantize(Decimal("0.01"))),
                 "stock": int(sku.get("stock", 0))} for sku in matching_skus(goods)]
        selected = None
        if spec is not None:
            selected = next((sku for sku in skus if set(CartService.parts(sku["spec"])) == set(CartService.parts(spec))), None)
            if selected is None:
                raise ValueError("该规格不存在，请选择商品实际规格")
        elif len(skus) == 1:
            selected = skus[0]
        detail_ref = secrets.token_urlsafe(16)
        data = {"goods_id": goods.id, "name": goods.name, "subtitle": goods.subtitle, "cover_url": goods.cover_url,
                "specs": goods.specs or [], "skus": skus, "selected": selected, "detail_ref": detail_ref,
                "description": re.sub(r"<[^>]*>", " ", goods.detail_html or "")[:1800],
                "observed_at": datetime.utcnow().isoformat() + "Z"}
        refs = self.state.get("details", {})
        refs[detail_ref] = {"goods_id": goods.id, "spec": selected["spec"] if selected else None, "time": time.time()}
        self.state["details"] = dict(list(refs.items())[-30:])
        self.state["detail"] = data
        self.event("goods_detail", data)
        return {"status": "ok", **data}

    def check_detail(self, goods_id, spec, detail_ref):
        detail = self.state.get("details", {}).get(detail_ref)
        if not detail or detail["goods_id"] != goods_id or detail["spec"] is None or time.time() - detail["time"] > 600:
            raise ValueError("请重新查询并选好完整规格")
        if set(CartService.parts(spec)) != set(CartService.parts(detail["spec"])):
            raise ValueError("商品规格已变化，请重新查询详情")

    def has_intent(self, kind):
        if self.action:
            return self.action.type == kind
        if re.search(r"不要|先不|不想|别|不买|不用|取消", self.message):
            return False
        if kind == "prepare_checkout" and self.state.get("awaiting_address"):
            if ordinal_number(self.message) or any(item["city"] and item["city"].removesuffix("市") in self.message
                                                  for item in self.state.get("addresses", [])):
                return True
        pattern = r"加购|加入.{0,3}购物车|加到.{0,3}购物车|放进.{0,3}购物车" if kind == "add_to_cart" else r"买|结算|下单|付款|支付|地址|收货|寄到|换|改"
        return bool(re.search(pattern, self.message))

    def add_to_cart(self, db, session, goods_id, spec, detail_ref, quantity=1):
        if not self.has_intent("add_to_cart"):
            raise ValueError("请先明确要加入购物车的商品")
        self.check_detail(goods_id, spec, detail_ref)
        get_goods_detail(db, goods_id)
        key = snapshot_hash([self.user_id, self.session_id, self.request_id, "cart", goods_id, CartService.normalize(spec)])
        db.query(AppUser).filter(AppUser.id == self.user_id).with_for_update().one()
        operation = db.get(AssistantOperation, key)
        if operation:
            if operation.result["requested_quantity"] != quantity:
                raise ValueError("同一轮数量不一致，请重新明确需要的数量")
            self.event("cart_updated", operation.result["cart"])
            return operation.result
        item = CartService(db).add(self.user_id, CartCreateIn(goods_id=goods_id, spec=spec, quantity=quantity), commit=False)
        cart = jsonable_encoder(CartService(db).list(self.user_id))
        result = {"status": "ok", "item": jsonable_encoder(item), "requested_quantity": quantity, "cart": cart}
        db.add(AssistantOperation(id=key, session_id=session.id, user_id=self.user_id, result=result))
        session.state = copy.deepcopy(self.state)
        db.commit()
        self.state["cart"] = cart
        record_success(self.tracking_request, "add_to_cart", goods_id=goods_id, event_id=key)
        self.event("cart_updated", cart)
        return result

    def get_cart(self, db, session):
        cart = jsonable_encoder(CartService(db).list(self.user_id))
        self.state["cart"] = cart
        self.event("cart_updated", cart)
        return {"status": "ok", **cart}

    def list_addresses(self, db, session):
        addresses = AddressService(db).list(self.user_id)
        data = public_addresses(addresses)
        self.state["addresses"] = data
        self.event("address_options", {"items": data})
        return {"status": "ok", "items": data, "manage_url": "/user/addresses"}

    def prepare_checkout(self, db, session, source="direct", items=None, cart_ids=None, address_id=None,
                         payment_method=None, draft_id=None):
        if not self.has_intent("prepare_checkout"):
            raise ValueError("请先明确要购买或结算的商品")
        previous = self.state.get("checkout")
        payment_method = payment_method or (previous or {}).get("payment_method", "alipay")
        if previous and previous.get("status") != "confirmed":
            draft_id = draft_id or previous["draft_id"]
            existing = db.get(AssistantCheckoutDraft, previous["draft_id"])
            if existing and existing.status == "ready":
                existing.status = "invalid"
            previous["status"] = "invalid"
            self.state["checkout"] = previous
            db.commit()
            self.event("checkout_invalidated", {"draft_id": previous["draft_id"]})
        pending = self.state.get("checkout_selection", {})
        if items is None and cart_ids is None and pending:
            source = pending["source"]
            items, cart_ids = pending["items"], pending["cart_ids"]
        raw_items = [GuideItem.model_validate(item).model_dump() for item in (items or [])]
        if len(raw_items) > 100:
            raise ValueError("单次最多结算100条商品明细")
        cart_ids = cart_ids or []
        if source == "direct":
            if not raw_items or cart_ids:
                raise ValueError("请先选好购买商品和完整规格")
            for item in raw_items:
                self.check_detail(item["goods_id"], item["spec"], item["detail_ref"])
        elif source != "cart" or raw_items or not cart_ids or len(cart_ids) > 100:
            raise ValueError("请选择明确的购物车商品")
        self.state["checkout_selection"] = {"source": source, "items": raw_items, "cart_ids": cart_ids}
        previous_addresses = self.state.get("addresses", [])
        addresses = AddressService(db).list(self.user_id)
        address_candidates = public_addresses(addresses)
        self.state["addresses"] = address_candidates
        self.event("address_options", {"items": address_candidates, "selection": self.state["checkout_selection"]})
        address_change = not self.action and (self.state.get("awaiting_address") or re.search(r"地址|收货|寄到|送到", self.message)
                                              or any(item["city"] and item["city"].removesuffix("市") in self.message for item in address_candidates))
        if (previous or self.state.get("awaiting_address")) and address_change:
            if address_id is None:
                self.state["awaiting_address"] = True
                return {"status": "needs_address", "message": "更换地址必须明确选择address_id后重新准备"}
            ordinal = ordinal_number(self.message)
            numbered_addresses = previous_addresses or address_candidates
            if ordinal and (not 1 <= ordinal <= len(numbered_addresses) or numbered_addresses[ordinal - 1]["address_id"] != address_id):
                raise ValueError("请按当前地址列表的编号选择收货地址")
            cities = [item for item in address_candidates if item["city"] and item["city"].removesuffix("市") in self.message]
            if len(cities) > 1 and not ordinal:
                self.state["awaiting_address"] = True
                return {"status": "needs_address", "message": "该城市有多个地址，请选择具体编号"}
            if cities and address_id not in {item["address_id"] for item in cities}:
                raise ValueError("所选地址与用户指定城市不符，请重新选择")
        if address_id is None:
            address_id = (previous or {}).get("address", {}).get("id")
            address_id = address_id or next((item["id"] for item in addresses if item["is_default"]), None)
            if address_id is None and len(addresses) == 1:
                address_id = addresses[0]["id"]
        if address_id is None:
            self.list_addresses(db, session)
            self.state["awaiting_address"] = True
            return {"status": "needs_address", "message": "请选择收货地址；没有地址请先到收货地址页面添加"}
        output = AssistantCheckoutService(db).prepare(session, source, raw_items, cart_ids, address_id, payment_method, draft_id)
        self.state["checkout"] = output
        self.state["awaiting_address"] = False
        session.state = copy.deepcopy(self.state)
        db.commit()
        self.event("checkout_prepared", output)
        return {"status": "ok", "draft_id": output["draft_id"], "version": output["version"], "amount": output["amount"],
                "items": output["items"], "address_id": address_id, "city": output["address"]["city_name"],
                "payment_method": payment_method, "message": "待确认卡已准备，请核对后点击「确认下单并支付」；尚未创建订单或扣款"}

    def search_kb(self, db, session, query, goods_id=None, limit=3):
        if len(query) > 300 or not 1 <= limit <= 3:
            raise ValueError("知识查询参数无效")
        items = search_knowledge(db, query, goods_id, limit)
        return {"status": "ok" if items else "not_found", "items": items}
