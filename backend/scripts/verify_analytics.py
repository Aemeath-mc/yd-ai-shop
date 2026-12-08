import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.business_supervisor import run_business_analysis, simple_domain, validate_findings
from app.db.postgres import Base, get_db
from app.models.admin import Admin
from app.models.categories import Category
from app.models.goods import Goods
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.support import SupportMessage, SupportSession
from app.models.user import AppUser
from app.router.admin.analytics import analysis_runner, metrics_factory, router
from app.schemas.analytics import AnalysisIn, AnalysisPeriod, AnalystReport, Finding, SupervisorPlan, SupervisorSummary
from app.service.analytics_metrics import previous_period, snapshot
from app.utils.security import create_access_token, create_user_access_token


class AnalyticsChecks(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        models = [Admin, AppUser, Category, Goods, Order, OrderItem, SupportSession, SupportMessage]
        Base.metadata.create_all(self.engine, tables=[model.__table__ for model in models])
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.period = AnalysisPeriod(start_date=date(2026, 10, 1), end_date=date(2026, 10, 7))
        self.db.add_all([Admin(id=1, username='admin', password='unused'),
                         AppUser(id=1, username='buyer_one', password='unused', create_time=datetime(2026, 9, 1)),
                         AppUser(id=2, username='buyer_two', password='unused', create_time=datetime(2026, 10, 2)),
                         Category(id=1, name='测试分类')])
        self.db.flush()
        self.db.add_all([Goods(id=1, name='测试商品', category_id=1, is_on_shelf=True, skus=[{'spec': '标准', 'stock': 3}]),
                         Goods(id=2, name='无销量商品', category_id=1, is_on_shelf=True, skus=[{'spec': '未知', 'stock': None}])])
        self.db.add_all([
            Order(id=1, order_no='PREVIOUS', user_id=1, pay_amount=50, status=3, create_time=datetime(2026, 9, 26)),
            Order(id=2, order_no='VALID', user_id=1, pay_amount=100, status=1, create_time=datetime(2026, 10, 2)),
            Order(id=3, order_no='VALID2', user_id=2, pay_amount=200, status=7, create_time=datetime(2026, 10, 3)),
            Order(id=4, order_no='VALID3', user_id=2, pay_amount=100, status=2, create_time=datetime(2026, 10, 4)),
            Order(id=5, order_no='REFUNDED', user_id=1, pay_amount=60, status=6, create_time=datetime(2026, 10, 4)),
            Order(id=6, order_no='CANCELLED', user_id=2, pay_amount=80, status=4, create_time=datetime(2026, 10, 4)),
            Order(id=7, order_no='END_BOUNDARY', user_id=2, pay_amount=999, status=1, create_time=datetime(2026, 10, 8)),
        ])
        self.db.flush()
        self.db.add_all([OrderItem(id=1, order_id=2, goods_id=1, product_name='历史名称', quantity=2, price=45, subtotal=90),
                         OrderItem(id=2, order_id=3, goods_id=1, product_name='历史名称', quantity=2, price=100, subtotal=200),
                         OrderItem(id=3, order_id=4, goods_id=1, product_name='历史名称', quantity=1, price=100, subtotal=100),
                         OrderItem(id=4, order_id=5, goods_id=1, product_name='退款商品', quantity=9, price=10, subtotal=90)])
        self.db.add(SupportSession(id='support-test', user_id=1, state='human', created_at=datetime(2026, 9, 30, 16, 10)))
        self.db.flush()
        self.db.add_all([
            SupportMessage(session_id='support-test', seq=1, sender_type='system', content='已为您转接人工客服，请稍候。您可继续留言，坐席接入后会看到。', created_at=datetime(2026, 9, 30, 16, 11)),
            SupportMessage(session_id='support-test', seq=2, sender_type='system', content='客服已接入，您可以直接对话。', created_at=datetime(2026, 9, 30, 16, 12)),
            SupportMessage(session_id='support-test', seq=3, sender_type='user', content='私密咨询原文不应提供给分析模型', created_at=datetime(2026, 9, 30, 16, 13)),
        ])
        self.db.commit()
        self.values = snapshot(self.db, self.period)
        app = FastAPI()
        app.include_router(router)
        def override_db():
            with self.factory() as db:
                yield db
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[metrics_factory] = lambda: self.factory
        self.app = app
        self.client = TestClient(app)
        self.admin_headers = {'Authorization': 'Bearer ' + create_access_token(1)}

    def metrics(self, domain):
        return {item['id']: item for item in self.values['domains'][domain]['metrics']}

    def test_sales_excludes_cancelled_and_refunded(self):
        self.assertEqual(self.metrics('trade')['trade.sales']['value'], '400.00')
        self.assertEqual(self.metrics('trade')['trade.orders']['value'], '3')

    def test_average_and_previous_period(self):
        self.assertEqual(self.metrics('trade')['trade.average']['value'], '133.33')
        self.assertEqual(self.metrics('trade')['trade.sales']['previous'], '50.00')
        self.assertEqual(self.metrics('trade')['trade.sales']['change_pct'], '700.00')

    def test_refund_is_state_metric(self):
        self.assertEqual(self.metrics('trade')['trade.refunded_amount']['value'], '60.00')
        self.assertIn('状态口径', self.metrics('trade')['trade.refunded_amount']['label'])

    def test_exclusive_end_and_zero_filled_trend(self):
        trend = self.values['domains']['trade']['trend']
        self.assertEqual(len(trend), 7)
        self.assertEqual(trend[0]['sales'], '0.00')
        self.assertEqual(sum(float(item['sales']) for item in trend), 400)

    def test_product_amount_uses_lines_not_order_header(self):
        goods = self.values['domains']['product']['top_goods'][0]
        self.assertEqual(goods['amount'], '390.00')
        self.assertEqual(goods['quantity'], 5)

    def test_stock_and_zero_sales(self):
        values = self.metrics('product')
        self.assertEqual(values['product.zero_goods']['value'], '1')
        self.assertEqual(values['product.low_stock']['value'], '1')
        self.assertEqual(values['product.unknown_stock']['value'], '1')

    def test_new_old_and_repeat_buyers(self):
        metrics = self.metrics('customer_service')
        self.assertEqual(metrics['customer_service.new_buyers']['value'], '1')
        self.assertEqual(metrics['customer_service.old_buyers']['value'], '1')
        self.assertEqual(metrics['customer_service.repeat_buyers']['value'], '1')
        self.assertEqual(metrics['customer_service.repeat_rate']['value'], '50.00')

    def test_support_utc_boundary_and_waiting(self):
        metrics = self.metrics('customer_service')
        self.assertEqual(metrics['customer_service.sessions']['value'], '1')
        self.assertEqual(metrics['customer_service.handoffs']['value'], '1')
        self.assertEqual(metrics['customer_service.accepted']['value'], '1')
        self.assertEqual(metrics['customer_service.waiting_seconds']['value'], '60.00')

    def test_snapshot_does_not_expose_private_data(self):
        import json
        output = json.dumps(self.values, ensure_ascii=False)
        self.assertNotIn('buyer_one', output)
        self.assertNotIn('私密咨询原文', output)
        self.assertNotIn('receiver_phone', output)
        self.assertNotIn('password', output)

    def test_empty_period_has_unknown_average(self):
        values = snapshot(self.db, AnalysisPeriod(start_date=date(2026, 8, 1), end_date=date(2026, 8, 7)))
        metrics = {item['id']: item for item in values['domains']['trade']['metrics']}
        self.assertIsNone(metrics['trade.average']['value'])
        self.assertIsNone(metrics['trade.sales']['change_pct'])

    def test_date_validation(self):
        for start, end in [(date(2026, 10, 8), date(2026, 10, 1)), (date(2026, 1, 1), date(2026, 10, 1))]:
            with self.assertRaises(ValidationError):
                AnalysisPeriod(start_date=start, end_date=end)

    def test_future_date_and_empty_question(self):
        with self.assertRaises(ValidationError):
            AnalysisPeriod(start_date=date(2099, 1, 1), end_date=date(2099, 1, 2))
        with self.assertRaises(ValidationError):
            AnalysisIn(question='   ')

    def test_previous_equal_length(self):
        previous = previous_period(self.period)
        self.assertEqual(previous.start_date, date(2026, 9, 24))
        self.assertEqual(previous.end_date, date(2026, 9, 30))

    def test_anonymous_and_storefront_user_rejected(self):
        path = '/admin/analytics/overview?start_date=2026-10-01&end_date=2026-10-07'
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path, headers={'Authorization': 'Bearer ' + create_user_access_token(1)}).status_code, 401)

    def test_admin_overview_and_validation(self):
        response = self.client.get('/admin/analytics/overview?start_date=2026-10-01&end_date=2026-10-07', headers=self.admin_headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['period']['start_date'], '2026-10-01')
        self.assertEqual(self.client.get('/admin/analytics/overview?start_date=2026-10-08&end_date=2026-10-01', headers=self.admin_headers).status_code, 422)

    def test_simple_question_skips_models(self):
        def fail():
            raise AssertionError('简单查询不应调用模型')
        result = run_business_analysis('有效销售额是多少？', self.values, model_factory=fail)
        self.assertEqual(result['plan']['mode'], 'direct')
        self.assertEqual([report['domain'] for report in result['reports']], ['trade'])

    def test_no_model_does_not_fabricate_analysis(self):
        result = run_business_analysis('综合分析本期表现', self.values, model_factory=lambda: (_ for _ in ()).throw(RuntimeError('missing key')))
        self.assertEqual(result['summary']['status'], 'unavailable')
        self.assertEqual(result['summary']['findings'], [])
        self.assertEqual(len(result['reports']), 3)

    def test_supervisor_dispatches_exactly_three_specialists_and_joins_once(self):
        calls = []
        class FakeModel:
            def with_structured_output(self, schema, **kwargs):
                self.schema = schema
                return self
            def invoke(self, messages):
                if self.schema is SupervisorPlan:
                    calls.append('plan')
                    return SupervisorPlan(domains=['trade', 'product', 'customer_service'], focus='综合分析')
                calls.append('summary')
                return SupervisorSummary(findings=[Finding(observation='可按销售和服务证据判断表现', evidence_ids=['trade.sales'])])
        def specialist(domain, evidence, question):
            calls.append(domain)
            return AnalystReport(findings=[Finding(observation='现有指标提供分析依据', evidence_ids=[next(iter(evidence))], suggestion='建议核对变化后再执行运营动作')])
        result = run_business_analysis('综合分析', self.values, model_factory=FakeModel, specialist_runner=specialist)
        self.assertEqual(calls.count('plan'), 1)
        self.assertEqual(calls.count('summary'), 1)
        self.assertEqual(len(result['reports']), 3)
        self.assertTrue(all(report['status'] == 'completed' for report in result['reports']))

    def test_invalid_citations_and_generated_numbers_are_rejected(self):
        bad = AnalystReport(findings=[Finding(observation='销售额为999元', evidence_ids=['trade.sales']),
                                      Finding(observation='没有依据的判断', evidence_ids=['invented.metric'])])
        self.assertEqual(validate_findings(bad, {'trade.sales': {}}), [])

    def test_analysis_endpoint_uses_read_snapshot_and_no_writes(self):
        self.app.dependency_overrides[analysis_runner] = lambda: lambda question, values: {'question': question, 'snapshot': values}
        before = self.db.query(Order).count()
        response = self.client.post('/admin/analytics/analyze', headers=self.admin_headers,
                                    json={'question': '查看销售额', 'start_date': '2026-10-01', 'end_date': '2026-10-07'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.db.query(Order).count(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
