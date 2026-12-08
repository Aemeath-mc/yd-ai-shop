import base64
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from Cryptodome.Hash import SHA256
from Cryptodome.PublicKey import RSA
from Cryptodome.Signature import pkcs1_15
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.postgres import get_db
from app.models.order import Order
from app.models.order_item import OrderItem
from app.router import orders as orders_router
from app.router.orders import router
from app.service import alipay_service
from app.service.storefront_order_service import StorefrontOrderService
from app.utils.user_deps import get_current_user


class AlipaySandboxChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app_key = RSA.generate(2048)
        cls.provider_key = RSA.generate(2048)

    def setUp(self):
        self.settings = patch.multiple(
            alipay_service,
            ALIPAY_APP_ID="offline_test_app",
            ALIPAY_APP_PRIVATE_KEY=self.app_key.export_key().decode(),
            ALIPAY_PUBLIC_KEY=self.provider_key.public_key().export_key().decode(),
        )
        self.settings.start()
        self.addCleanup(self.settings.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Order.__table__.create(self.engine)
        OrderItem.__table__.create(self.engine)
        self.db = Session(self.engine)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.order = Order(order_no="OFFLINE_ORDER", user_id=1, total_amount=Decimal("88.00"),
                           pay_amount=Decimal("88.00"), status=0)
        self.db.add(self.order)
        self.db.commit()
        self.service = StorefrontOrderService(self.db)

    def signed_return(self, **changes):
        params = {"app_id": "offline_test_app", "out_trade_no": "OFFLINE_ORDER",
                  "total_amount": "88.00", "trade_status": "TRADE_SUCCESS"}
        params.update(changes)
        params = {name: value for name, value in params.items() if value is not None}
        message = "&".join(f"{name}={value}" for name, value in sorted(params.items()))
        params["sign"] = base64.b64encode(pkcs1_15.new(self.provider_key).sign(SHA256.new(message.encode()))).decode()
        params["sign_type"] = "RSA2"
        return params

    def test_payment_url_is_signed_offline(self):
        url = alipay_service.build_pay_url("OFFLINE_ORDER", "88.00", "测试商品")
        self.assertEqual(urlsplit(url).netloc, "openapi-sandbox.dl.alipaydev.com")
        params = {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
        self.assertEqual(params["method"], "alipay.trade.page.pay")
        self.assertEqual(params["return_url"], alipay_service.ALIPAY_RETURN_URL)
        self.assertEqual(params["sign_type"], "RSA2")
        self.assertEqual(json.loads(params["biz_content"])["total_amount"], "88.00")
        signature = params.pop("sign")
        message = "&".join(f"{name}={value}" for name, value in sorted(params.items()))
        pkcs1_15.new(self.app_key.public_key()).verify(SHA256.new(message.encode()), base64.b64decode(signature))
        self.assertEqual(self.order.status, 0)

    def test_malformed_private_key_has_safe_error(self):
        with patch.object(alipay_service, "ALIPAY_APP_PRIVATE_KEY", "invalid-key"):
            with self.assertRaisesRegex(RuntimeError, "应用私钥格式无效"):
                alipay_service.build_pay_url("OFFLINE_ORDER", "88.00", "商品")

    def test_bare_private_keys_support_pkcs1_and_pkcs8(self):
        for encoding in (1, 8):
            private_body = base64.b64encode(self.app_key.export_key(format="DER", pkcs=encoding)).decode()
            public_body = base64.b64encode(self.provider_key.public_key().export_key(format="DER")).decode()
            with self.subTest(encoding=encoding), patch.multiple(
                alipay_service, ALIPAY_APP_PRIVATE_KEY=private_body, ALIPAY_PUBLIC_KEY=public_body
            ):
                url = alipay_service.build_pay_url("OFFLINE_ORDER", "88.00", "商品")
                self.assertIn("alipay.trade.page.pay", url)

    def test_escaped_pem_newlines_are_supported(self):
        with patch.object(alipay_service, "ALIPAY_APP_PRIVATE_KEY", self.app_key.export_key(pkcs=8).decode().replace("\n", "\\n")):
            url = alipay_service.build_pay_url("OFFLINE_ORDER", "88.00", "商品")
            self.assertIn("alipay.trade.page.pay", url)

    def test_malformed_public_key_has_safe_error(self):
        with patch.object(alipay_service, "ALIPAY_PUBLIC_KEY", "invalid-key"):
            with self.assertRaisesRegex(RuntimeError, "支付宝公钥格式无效"):
                alipay_service.build_pay_url("OFFLINE_ORDER", "88.00", "商品")

    def test_tampered_return_is_rejected(self):
        params = self.signed_return()
        params["total_amount"] = "0.01"
        self.assertFalse(self.service.complete_alipay(params))
        self.assertEqual(self.order.status, 0)

    def test_wrong_app_is_rejected(self):
        self.assertFalse(self.service.complete_alipay(self.signed_return(app_id="another_app")))

    def test_unsuccessful_trade_is_rejected(self):
        self.assertFalse(self.service.complete_alipay(self.signed_return(trade_status="WAIT_BUYER_PAY")))
        self.assertEqual(self.order.status, 0)

    def test_wrong_amount_is_rejected(self):
        self.assertFalse(self.service.complete_alipay(self.signed_return(total_amount="89.00")))
        self.assertEqual(self.order.status, 0)

    def test_invalid_amount_is_rejected(self):
        for amount in ("NaN", "Infinity", "invalid"):
            self.assertFalse(self.service.complete_alipay(self.signed_return(total_amount=amount)))
        self.assertEqual(self.order.status, 0)

    def test_successful_return_is_idempotent(self):
        params = self.signed_return()
        self.assertTrue(self.service.complete_alipay(params))
        self.assertEqual(self.order.status, 1)
        self.assertEqual(self.order.pay_type, "alipay")
        pay_time = self.order.pay_time
        self.assertTrue(self.service.complete_alipay(params))
        self.assertEqual(self.order.pay_time, pay_time)

    def test_missing_status_uses_mocked_provider_query(self):
        with patch("app.service.storefront_order_service.query_trade", return_value={
            "out_trade_no": "OFFLINE_ORDER", "trade_status": "TRADE_SUCCESS", "total_amount": "88.00"
        }) as query:
            self.assertTrue(self.service.complete_alipay(self.signed_return(trade_status=None)))
            query.assert_called_once_with("OFFLINE_ORDER")
        self.assertEqual(self.order.status, 1)

    def test_query_failure_keeps_pending(self):
        with patch("app.service.storefront_order_service.query_trade", side_effect=RuntimeError("offline")):
            self.assertFalse(self.service.complete_alipay(self.signed_return(trade_status=None)))
        self.assertEqual(self.order.status, 0)

    def test_cancelled_order_is_not_paid(self):
        self.order.status = 4
        self.db.commit()
        self.assertFalse(self.service.complete_alipay(self.signed_return()))
        self.assertEqual(self.order.status, 4)

    def test_other_users_order_cannot_be_paid(self):
        with self.assertRaisesRegex(ValueError, "订单不存在"):
            self.service.pay_alipay(2, self.order.id)

    def test_provider_query_error_is_safe(self):
        client = SimpleNamespace(api_alipay_trade_query=lambda **kwargs: {"code": "40004"})
        with patch.object(alipay_service, "_client", return_value=client):
            with self.assertRaisesRegex(RuntimeError, "尚未确认"):
                alipay_service.query_trade("OFFLINE_ORDER")

    def test_route_returns_configured_orders_page(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
        with patch.object(orders_router, "STOREFRONT_ORDERS_URL", "http://localhost/user/orders"), TestClient(app) as client:
            response = client.get("/orders/alipay/return", follow_redirects=False)
            self.assertEqual(response.status_code, 302)
            self.assertEqual(response.headers["location"], "http://localhost/user/orders")
            with patch.object(alipay_service, "ALIPAY_APP_PRIVATE_KEY", "invalid-key"):
                response = client.post(f"/orders/{self.order.id}/pay/alipay")
                self.assertEqual(response.status_code, 503)
                self.assertIn("应用私钥格式无效", response.json()["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
