import sys
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import Base, get_db
from app.models.address import Address
from app.models.balance_log import BalanceLog
from app.models.cart import Cart
from app.models.categories import Category
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.regions import Region
from app.models.review import GoodsReview
from app.models.user import AppUser
from app.router.goods import router as goods_router
from app.router.orders import router as orders_router
from app.schemas.order import OrderOut
from app.service import dashboard_service, order_service
from app.utils.security import create_access_token, create_user_access_token


class ChapterChecks(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.db.add_all([
            AppUser(id=1, username="review_buyer", nickname="云东买家", password="unused", balance=1000),
            AppUser(id=2, username="other_buyer", password="unused", balance=0),
            Category(id=1, name="一级", is_enabled=True),
        ])
        self.db.flush()
        self.db.add(Category(id=2, name="二级", parent_id=1, is_enabled=True))
        self.db.flush()
        self.db.add_all([
            Goods(id=1, name="验收商品", category_id=2, min_price=10, sales=1, is_on_shelf=True,
                  specs=[{"name": "颜色", "values": ["白"]}], gallery_urls=[],
                  skus=[{"spec": "颜色:白", "price": 10, "stock": 8}]),
            Region(id=1, name="测试省", level=1, is_enabled=True),
            Region(id=2, name="测试市", parent_id=1, level=2, is_enabled=True),
            Address(id=1, user_id=1, receiver_name="测试", phone="13800138000", province_id=1,
                    city_id=2, detail="测试地址", is_default=True),
            Order(id=1, order_no="CH13_REVIEW", user_id=1, total_amount=20, pay_amount=20,
                  status=2, pay_type="balance", create_time=datetime.now()),
            OrderItem(id=1, order_id=1, goods_id=1, product_name="验收商品", spec="颜色:白",
                      price=10, quantity=1, subtotal=10),
            OrderItem(id=2, order_id=1, goods_id=1, product_name="验收商品另一规格", spec="颜色:黑",
                      price=10, quantity=1, subtotal=10),
        ])
        self.db.commit()
        self.app = FastAPI()
        self.app.include_router(goods_router)
        self.app.include_router(orders_router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.client.headers["Authorization"] = "Bearer " + create_user_access_token(1)

    def receive(self):
        response = self.client.post("/orders/1/receive")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "pending_review")
        return response.json()

    def payload(self):
        return {"items": [{"order_item_id": 1, "rating": 5, "content": "  舒适好用  "},
                          {"order_item_id": 2, "rating": 1, "content": "另一规格体验"}]}

    def test_receive_review_and_public_display(self):
        self.receive()
        response = self.client.post("/orders/1/reviews", json=self.payload())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "completed")
        self.client.headers.clear()
        response = self.client.get("/goods/1/reviews")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual({item["rating"] for item in data["items"]}, {1, 5})
        first = next(item for item in data["items"] if item["rating"] == 5)
        self.assertEqual(first["content"], "舒适好用")
        self.assertEqual(first["nickname"], "云东买家")
        self.assertEqual(first["spec"], "颜色:白")
        self.assertIsNone(first["avatar"])
        self.assertTrue(first["created_at"])
        self.assertNotIn("user_id", first)
        self.assertNotIn("order_id", first)

    def test_empty_reviews_and_pagination(self):
        self.assertEqual(self.client.get("/goods/1/reviews").json()["items"], [])
        self.receive()
        self.client.post("/orders/1/reviews", json=self.payload())
        page = self.client.get("/goods/1/reviews?page=2&limit=1").json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(self.client.get("/goods/1/reviews?page=3&limit=1").json()["items"], [])
        for query in ("page=0", "limit=0", "limit=101"):
            self.assertEqual(self.client.get("/goods/1/reviews?" + query).status_code, 422)

    def test_review_requires_receipt(self):
        response = self.client.post("/orders/1/reviews", json=self.payload())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.db.query(GoodsReview).count(), 0)

    def test_repeat_receive_and_repeat_review_rejected(self):
        self.receive()
        self.assertEqual(self.client.post("/orders/1/receive").status_code, 400)
        self.assertEqual(self.client.post("/orders/1/reviews", json=self.payload()).status_code, 200)
        self.assertEqual(self.client.post("/orders/1/reviews", json=self.payload()).status_code, 400)
        self.assertEqual(self.db.query(GoodsReview).count(), 2)

    def test_ownership_and_authentication(self):
        self.client.headers.clear()
        for path in ("/orders/1/receive", "/orders/1/reviews"):
            self.assertEqual(self.client.post(path, json=self.payload()).status_code, 401)
        for token in (create_user_access_token(2), create_access_token(1)):
            self.client.headers["Authorization"] = "Bearer " + token
            self.assertIn(self.client.post("/orders/1/receive").status_code, (400, 401))
            self.assertIn(self.client.post("/orders/1/reviews", json=self.payload()).status_code, (400, 401))
        self.assertEqual(self.db.get(Order, 1).status, 2)

    def test_invalid_rating_and_content(self):
        self.receive()
        for rating in (0, 6, 2.5, "5", True):
            payload = self.payload()
            payload["items"][0]["rating"] = rating
            self.assertEqual(self.client.post("/orders/1/reviews", json=payload).status_code, 422)
        for content in ("", "   ", "长" * 1001):
            payload = self.payload()
            payload["items"][0]["content"] = content
            self.assertEqual(self.client.post("/orders/1/reviews", json=payload).status_code, 422)
        self.assertEqual(self.db.query(GoodsReview).count(), 0)

    def test_all_items_required_and_no_duplicate_or_forged_item(self):
        self.receive()
        first, second = self.payload()["items"]
        for items in ([first], [first, first], [first, {**second, "order_item_id": 999}], []):
            self.assertIn(self.client.post("/orders/1/reviews", json={"items": items}).status_code, (400, 422))
        self.assertEqual(self.db.query(GoodsReview).count(), 0)
        self.assertEqual(self.db.get(Order, 1).status, 7)

    def test_only_pending_receive_can_be_received(self):
        for status in (0, 1, 3, 4, 5, 6, 7):
            self.db.get(Order, 1).status = status
            self.db.commit()
            self.assertEqual(self.client.post("/orders/1/receive").status_code, 400)

    def test_review_retains_order_spec_snapshot(self):
        self.receive()
        self.db.get(Goods, 1).name = "已修改商品名称"
        self.db.commit()
        self.client.post("/orders/1/reviews", json=self.payload())
        self.assertEqual({row.spec for row in self.db.query(GoodsReview)}, {"颜色:白", "颜色:黑"})

    def test_disabled_goods_and_missing_goods_reviews_are_hidden(self):
        self.assertEqual(self.client.get("/goods/999/reviews").status_code, 404)
        self.db.get(Goods, 1).is_on_shelf = False
        self.db.commit()
        self.assertEqual(self.client.get("/goods/1").status_code, 404)
        self.assertEqual(self.client.get("/goods/1/reviews").status_code, 404)

    def test_pending_review_filter_admin_and_dashboard(self):
        self.receive()
        self.assertEqual(self.client.get("/orders?status=pending_review").json()["items"][0]["id"], 1)
        self.assertEqual(self.client.get("/orders?status=completed").json()["items"], [])
        self.assertEqual(OrderOut.model_validate(order_service.serialize_order(self.db.get(Order, 1))).status, "pending_review")
        self.assertEqual(dashboard_service.overview(self.db)["total_gmv"], Decimal("20"))

    def test_selected_cart_checkout_and_cancel_restores_stock_once(self):
        self.db.add_all([Cart(id=1, user_id=1, goods_id=1, spec="颜色:白", quantity=2),
                         Cart(id=2, user_id=2, goods_id=1, spec="颜色:白", quantity=1)])
        self.db.commit()
        response = self.client.post("/orders", json={"address_id": 1, "cart_ids": [1, 2], "payment_method": "alipay"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.db.query(Cart).count(), 2)
        response = self.client.post("/orders", json={"address_id": 1, "cart_ids": [1], "payment_method": "alipay"})
        self.assertEqual(response.status_code, 201, response.text)
        order_id = response.json()["id"]
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 6)
        self.assertEqual(self.db.query(Cart).count(), 1)
        self.assertEqual(self.client.post(f"/orders/{order_id}/cancel").status_code, 200)
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 8)
        self.assertEqual(self.client.post(f"/orders/{order_id}/cancel").status_code, 400)
        self.assertEqual(self.db.get(Goods, 1).skus[0]["stock"], 8)

    def test_balance_payment_is_not_repeated(self):
        self.db.add(Cart(id=1, user_id=1, goods_id=1, spec="颜色:白", quantity=1))
        self.db.commit()
        response = self.client.post("/orders", json={"address_id": 1, "cart_ids": [1], "payment_method": "balance"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["status"], "pending_ship")
        self.assertEqual(self.db.get(AppUser, 1).balance, Decimal("990"))
        self.assertEqual(self.client.post(f'/orders/{response.json()["id"]}/pay/balance').status_code, 400)
        self.assertEqual(self.db.query(BalanceLog).count(), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
