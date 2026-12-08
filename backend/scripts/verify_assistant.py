import io
import json
import sys
import unittest
import wave
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import Base, get_db
from app.models.address import Address
from app.models.assistant import AssistantCheckoutDraft, AssistantOperation, AssistantSession
from app.models.balance_log import BalanceLog
from app.models.cart import Cart
from app.models.categories import Category
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.regions import Region
from app.models.review import GoodsReview
from app.models.user import AppUser
from app.router.assistant import guide_session_factory, router
from app.schemas.assistant import GuideMessageIn
from app.service.assistant_checkout_service import AssistantCheckoutService
from app.service.assistant_service import create_session, own_session
from app.service.assistant_tool_service import GuideContext
from app.service.assistant_voice_service import synthesize, validate_recording
from app.utils.security import create_access_token, create_user_access_token


class GuideChecks(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.db.add_all([AppUser(id=1, username="guide_buyer", password="unused", balance=1000),
                         AppUser(id=2, username="other_buyer", password="unused", balance=0),
                         Category(id=1, name="一级", is_enabled=True)])
        self.db.flush()
        self.db.add(Category(id=2, name="运动鞋", parent_id=1, is_enabled=True))
        self.db.flush()
        self.db.add_all([
            Goods(id=1, name="导购验收运动鞋", category_id=2, min_price=100, sales=0, is_on_shelf=True,
                  specs=[{"name": "颜色", "values": ["黑色", "白色"]}],
                  skus=[{"spec": "颜色:黑色", "price": 100, "stock": 8}, {"spec": "颜色:白色", "price": 120, "stock": 0}]),
            Region(id=1, name="测试省", level=1, is_enabled=True),
            Region(id=2, name="杭州", parent_id=1, level=2, is_enabled=True),
            Address(id=1, user_id=1, receiver_name="测试甲", phone="13800138000", province_id=1, city_id=2,
                    detail="一号地址", is_default=True),
            Address(id=2, user_id=1, receiver_name="测试乙", phone="13800138001", province_id=1, city_id=2,
                    detail="二号地址", is_default=False),
            Address(id=3, user_id=2, receiver_name="其他用户", phone="13800138002", province_id=1, city_id=2,
                    detail="他人地址", is_default=True),
            Cart(id=1, user_id=1, goods_id=1, spec="颜色:黑色", quantity=1),
        ])
        self.db.commit()
        self.session = create_session(self.db, 1)
        self.session_id = self.session["session_id"]
        self.events = []
        row = self.db.get(AssistantSession, self.session_id)
        row.running_request = "verify-request"
        self.db.commit()
        self.context = GuideContext(self.session_id, "verify-request", 1, {}, self.factory,
                                    lambda kind, data: self.events.append((kind, data)), message="我要立即购买，加入购物车")
        self.app = FastAPI()
        self.app.include_router(router)
        def database():
            with self.factory() as db:
                yield db
        self.app.dependency_overrides[get_db] = database
        self.app.dependency_overrides[guide_session_factory] = lambda: self.factory
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.client.headers["Authorization"] = "Bearer " + create_user_access_token(1)

    def item(self):
        result = self.context.call("get_goods_detail", {"goods_id": 1, "spec": "颜色:黑色"})
        self.assertEqual(result["status"], "ok")
        return {"goods_id": 1, "spec": "颜色:黑色", "quantity": 1, "detail_ref": result["detail_ref"]}

    def prepare(self, payment_method="balance"):
        item = self.item()
        result = self.context.call("prepare_checkout", {"source": "direct", "items": [item], "cart_ids": [],
                                                       "address_id": 1, "payment_method": payment_method})
        self.assertEqual(result["status"], "ok", result)
        return result

    def finish_turn(self):
        self.db.expire_all()
        row = self.db.get(AssistantSession, self.session_id)
        row.running_request = None
        row.busy_until = None
        self.db.commit()

    def test_prepare_has_no_business_side_effects(self):
        self.prepare()
        self.db.expire_all()
        self.assertEqual(self.db.query(Order).count(), 0)
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 8)
        self.assertEqual(self.db.get(Goods, 1).sales, 0)
        self.assertEqual(self.db.get(AppUser, 1).balance, 1000)
        self.assertEqual(self.db.get(Cart, 1).quantity, 1)
        self.assertEqual(self.db.query(BalanceLog).count(), 0)

    def test_cart_add_retry_is_idempotent(self):
        item = self.item()
        first = self.context.call("add_to_cart", item)
        second = self.context.call("add_to_cart", item)
        self.assertEqual(first, second)
        self.db.expire_all()
        self.assertEqual(self.db.get(Cart, 1).quantity, 2)
        conflict = self.context.call("add_to_cart", {**item, "quantity": 3})
        self.assertEqual(conflict["status"], "error")

    def test_write_requires_explicit_intent(self):
        item = self.item()
        self.context.message = "这双鞋有什么颜色"
        self.assertEqual(self.context.call("add_to_cart", item)["status"], "error")
        self.assertEqual(self.context.call("prepare_checkout", {"items": [item], "address_id": 1})["status"], "error")

    def test_detail_reference_and_stock_validation(self):
        item = self.item()
        self.assertEqual(self.context.call("add_to_cart", {**item, "detail_ref": "forged"})["status"], "error")
        self.assertEqual(self.context.call("add_to_cart", {**item, "spec": "颜色:白色"})["status"], "error")
        self.assertEqual(self.context.call("add_to_cart", {**item, "quantity": 999})["status"], "error")

    def test_address_change_invalidates_old_card(self):
        first = self.prepare()
        second = self.context.call("prepare_checkout", {"address_id": 2, "draft_id": first["draft_id"]})
        self.assertEqual(second["status"], "ok", second)
        self.assertEqual(second["version"], 2)
        self.db.expire_all()
        self.assertEqual(self.db.get(AssistantCheckoutDraft, first["draft_id"]).status, "invalid")
        draft = self.db.get(AssistantCheckoutDraft, second["draft_id"])
        self.assertEqual(draft.snapshot["address"]["id"], 2)
        self.assertEqual(self.db.query(Order).count(), 0)

    def test_other_user_address_and_draft_are_rejected(self):
        item = self.item()
        result = self.context.call("prepare_checkout", {"items": [item], "address_id": 3})
        self.assertEqual(result["status"], "error")
        result = self.prepare()
        self.client.headers["Authorization"] = "Bearer " + create_user_access_token(2)
        self.assertEqual(self.client.get(f"/assistant/checkouts/{result['draft_id']}").status_code, 404)

    def test_direct_confirm_once_preserves_unrelated_cart(self):
        draft = self.prepare()
        self.finish_turn()
        first = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": draft["version"]})
        self.assertEqual(first.status_code, 200, first.text)
        second = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": draft["version"]})
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json()["order"]["id"], second.json()["order"]["id"])
        self.db.expire_all()
        self.assertEqual(self.db.query(Order).count(), 1)
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 7)
        self.assertEqual(self.db.get(AppUser, 1).balance, 900)
        self.assertEqual(self.db.query(BalanceLog).count(), 1)
        self.assertIsNotNone(self.db.get(Cart, 1))

    def test_changed_price_requires_new_confirmation(self):
        draft = self.prepare()
        self.finish_turn()
        goods = self.db.get(Goods, 1)
        goods.skus = [{"spec": "颜色:黑色", "price": 105, "stock": 8}]
        self.db.commit()
        response = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.db.query(Order).count(), 0)

    def test_changed_address_requires_new_confirmation(self):
        draft = self.prepare()
        self.finish_turn()
        self.db.get(Address, 1).detail = "新地址"
        self.db.commit()
        response = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
        self.assertEqual(response.status_code, 409)

    def test_expired_and_wrong_version_are_rejected(self):
        draft = self.prepare()
        self.finish_turn()
        response = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 999})
        self.assertEqual(response.status_code, 409)
        self.db.get(AssistantCheckoutDraft, draft["draft_id"]).expires_at = datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        response = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
        self.assertEqual(response.status_code, 409)

    def test_balance_failure_rolls_back_all_changes(self):
        draft = self.prepare()
        self.finish_turn()
        self.db.get(AppUser, 1).balance = 0
        self.db.commit()
        response = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
        self.assertEqual(response.status_code, 400)
        self.db.expire_all()
        self.assertEqual(self.db.query(Order).count(), 0)
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 8)
        self.assertEqual(self.db.get(AssistantCheckoutDraft, draft["draft_id"]).status, "ready")

    def test_payment_url_failure_retries_same_pending_order(self):
        draft = self.prepare("alipay")
        self.finish_turn()
        with patch("app.service.storefront_order_service.StorefrontOrderService.pay_alipay", side_effect=RuntimeError("offline")):
            first = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
            second = self.client.post(f"/assistant/checkouts/{draft['draft_id']}/confirm", json={"version": 1})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["order"]["status"], "pending_payment")
        self.assertIn("payment_error", first.json())
        self.assertEqual(first.json()["order"]["id"], second.json()["order"]["id"])
        self.db.expire_all()
        self.assertEqual(self.db.get(AppUser, 1).balance, 1000)

    def test_empty_cart_selection_is_rejected(self):
        with self.assertRaises(ValueError):
            AssistantCheckoutService(self.db).snapshot(1, "cart", [], [], 1, "alipay")

    def test_addresses_to_model_are_masked(self):
        result = self.context.call("list_addresses", {})
        rendered = json.dumps(result, ensure_ascii=False)
        self.assertNotIn("13800138000", rendered)
        self.assertNotIn("一号地址", rendered)
        self.assertNotIn("其他用户", rendered)
        self.assertEqual(len(result["items"]), 2)

    def test_anonymous_access_and_identity_validation(self):
        anonymous = create_session(self.db, None)
        self.client.headers.pop("Authorization")
        path = f"/assistant/sessions/{anonymous['session_id']}"
        self.assertEqual(self.client.get(path).status_code, 404)
        response = self.client.get(path, headers={"X-Guide-Token": anonymous["anonymous_token"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(path, headers={"Authorization": "Bearer invalid"}).status_code, 401)
        self.assertEqual(self.client.get(path, headers={"Authorization": "Bearer " + create_access_token(1)}).status_code, 401)

    def test_anonymous_cart_tool_returns_login(self):
        anonymous = create_session(self.db, None)
        row = self.db.get(AssistantSession, anonymous["session_id"])
        row.running_request = "anonymous-test"
        self.db.commit()
        context = GuideContext(row.id, "anonymous-test", None, {}, self.factory, lambda *args: None, message="加入购物车")
        result = context.call("add_to_cart", {"goods_id": 1, "spec": "颜色:黑色", "detail_ref": "unused"})
        self.assertEqual(result["status"], "login_required")

    def test_stream_replay_no_repeated_model_or_side_effect(self):
        self.finish_turn()
        payload = {"request_id": "stream-replay-test", "message": "你好"}
        with patch("app.agents.shopping_guide.run_agent", return_value="请告诉我想买什么。") as agent:
            first = self.client.post(f"/assistant/sessions/{self.session_id}/messages", json=payload)
            second = self.client.post(f"/assistant/sessions/{self.session_id}/messages", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.text, second.text)
        self.assertIn('"type": "done"', first.text)
        self.assertEqual(agent.call_count, 1)
        conflict = self.client.post(f"/assistant/sessions/{self.session_id}/messages", json={**payload, "message": "换个内容"})
        self.assertEqual(conflict.status_code, 409)

    def test_policy_bypasses_model(self):
        self.finish_turn()
        with patch("app.agents.shopping_guide.run_agent") as agent:
            response = self.client.post(f"/assistant/sessions/{self.session_id}/messages",
                                        json={"request_id": "policy-request-test", "message": "能退货吗，运费多少"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("客服", response.text)
        agent.assert_not_called()

    def test_fabricated_success_is_not_displayed(self):
        self.finish_turn()
        with patch("app.agents.shopping_guide.run_agent", return_value="已经下单并支付成功"):
            response = self.client.post(f"/assistant/sessions/{self.session_id}/messages",
                                        json={"request_id": "fabricated-test", "message": "看看商品"})
        self.assertNotIn("已经下单并支付成功", response.text)
        self.assertEqual(self.db.query(Order).count(), 0)

    def test_knowledge_empty_and_policy_block(self):
        self.assertEqual(self.context.call("search_kb", {"query": "运动鞋材质"})["status"], "not_found")
        self.assertEqual(self.context.call("search_kb", {"query": "退款政策"})["items"], [])

    def test_audio_format_and_duration_validation(self):
        with self.assertRaises(ValueError):
            validate_recording(b"invalid")
        output = io.BytesIO()
        with wave.open(output, "wb") as target:
            target.setnchannels(1); target.setsampwidth(2); target.setframerate(16000)
            target.writeframes(b"\0\0" * 16000)
        validate_recording(output.getvalue())

    def test_audio_only_uses_verified_current_answer(self):
        self.finish_turn()
        path = f"/assistant/sessions/{self.session_id}/voice/speak"
        response = self.client.post(path, json={"request_id": "forged-request"})
        self.assertEqual(response.status_code, 409)

    def test_changed_tts_text_is_rejected(self):
        with patch("app.service.assistant_voice_service.omni_stream", return_value=("已付款", "AAAA")):
            with self.assertRaises(RuntimeError):
                synthesize("请核对商品后再确认")

    def test_anonymous_claim_retains_only_public_selection(self):
        anonymous = create_session(self.db, None)
        row = self.db.get(AssistantSession, anonymous["session_id"])
        row.state = {"recommendations": {"items": [{"goods_id": 1}]}, "cart": {"items": [1]}, "checkout": {"draft_id": "fake"}}
        self.db.commit()
        response = self.client.post(f"/assistant/sessions/{row.id}/claim", headers={"X-Guide-Token": anonymous["anonymous_token"]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("recommendations", response.json()["state"])
        self.assertNotIn("cart", response.json()["state"])
        self.assertNotIn("checkout", response.json()["state"])
        self.client.headers["Authorization"] = "Bearer " + create_user_access_token(2)
        self.assertEqual(self.client.get(f"/assistant/sessions/{row.id}").status_code, 404)

    def test_no_guessed_inventory_or_features_in_model_reply(self):
        self.finish_turn()
        def agent(context):
            result = {"status": "ok", "items": [{"index": 1, "name": "真实商品", "min_price": "100", "reason": "真实副标题"}]}
            context.results.append({"tool": "search_goods", "result": result})
            return "库存999件，续航40小时，支持防水"
        with patch("app.agents.shopping_guide.run_agent", side_effect=agent):
            response = self.client.post(f"/assistant/sessions/{self.session_id}/messages",
                                        json={"request_id": "facts-only-test", "message": "推荐商品"})
        self.assertNotIn("库存999", response.text)
        self.assertNotIn("40小时", response.text)
        self.assertIn("真实商品", response.text)

    def test_wrong_recommendation_ordinal_is_rejected(self):
        self.context.state["recommendations"] = {"items": [{"goods_id": 99}, {"goods_id": 1}]}
        self.context.message = "第一个"
        result = self.context.call("get_goods_detail", {"goods_id": 1})
        self.assertEqual(result["status"], "error")

    def test_ambiguous_city_requires_address_selection(self):
        draft = self.prepare()
        self.context.message = "改杭州的地址"
        result = self.context.call("prepare_checkout", {"address_id": 2, "draft_id": draft["draft_id"]})
        self.assertEqual(result["status"], "needs_address")
        self.db.expire_all()
        self.assertEqual(self.db.get(AssistantCheckoutDraft, draft["draft_id"]).status, "invalid")

    def test_address_ordinal_can_complete_pending_checkout(self):
        self.db.get(Address, 1).is_default = False
        self.db.commit()
        item = self.item()
        result = self.context.call("prepare_checkout", {"items": [item]})
        self.assertEqual(result["status"], "needs_address")
        self.context.message = "第二个"
        addresses = self.context.state["addresses"]
        result = self.context.call("prepare_checkout", {"address_id": addresses[1]["address_id"]})
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["address_id"], addresses[1]["address_id"])

    def test_quantity_update_keeps_address_and_increments_version(self):
        first = self.prepare()
        item = {**self.context.state["checkout_selection"]["items"][0], "quantity": 2}
        self.context.message = "数量改成2件"
        second = self.context.call("prepare_checkout", {"items": [item]})
        self.assertEqual(second["status"], "ok", second)
        self.assertEqual(second["address_id"], 1)
        self.assertEqual(second["payment_method"], "balance")
        self.assertEqual(second["version"], first["version"] + 1)
        self.assertEqual(second["amount"], "200.00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
