import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import Base, get_db
from app.models.admin import Admin
from app.models.cart import Cart
from app.models.categories import Category
from app.models.goods import Goods
from app.models.tracking import TrackingEvent
from app.models.user import AppUser
from app.router.admin.analytics import metrics_factory, router as admin_router
from app.router.cart import router as cart_router
from app.router.tracking import router
from app.schemas.analytics import AnalysisPeriod, today
from app.schemas.tracking import TrackingBatch
from app.service.tracking_service import collect, overview, record_success
from app.utils.security import create_access_token, create_user_access_token


class TrackingChecks(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine, tables=[model.__table__ for model in [Admin, AppUser, Category, Goods, Cart, TrackingEvent]])
        self.factory = sessionmaker(bind=self.engine)
        self.db = self.factory()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.db.add_all([Admin(id=1, username='admin', password='unused'), AppUser(id=1, username='buyer', password='unused'), Category(id=1, name='分类')])
        self.db.flush()
        self.db.add(Goods(id=1, name='真实测试商品', category_id=1, is_on_shelf=True, skus=[{'spec': '标准', 'stock': 10, 'price': 1}]))
        self.db.commit()
        self.visitor = str(uuid4())
        self.session = str(uuid4())
        self.period = AnalysisPeriod(start_date=today(), end_date=today())
        self.start = datetime.combine(today(), datetime.min.time()) - timedelta(hours=8)
        app = FastAPI()
        for routes in [router, admin_router, cart_router]:
            app.include_router(routes)
        def override_db():
            with self.factory() as db:
                yield db
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[metrics_factory] = lambda: self.factory
        self.client = TestClient(app)
        self.admin = {'Authorization': 'Bearer ' + create_access_token(1)}
        self.user = {'Authorization': 'Bearer ' + create_user_access_token(1), 'X-Visitor-Id': self.visitor,
                     'X-Visit-Session': self.session, 'X-Page-Path': '/goods/1?phone=private'}

    def event(self, kind='page_view', **values):
        return {'event_id': str(uuid4()), 'visitor_id': self.visitor, 'session_id': self.session,
                'event_type': kind, 'path': '/', **values}

    def add(self, kind, offset, session=None):
        self.db.add(TrackingEvent(event_id=str(uuid4()), visitor_id=self.visitor, session_id=session or self.session,
                    event_type=kind, path='/', created_at=self.start + timedelta(seconds=offset), source='server' if kind in {'add_to_cart', 'order_created'} else 'browser'))
        self.db.commit()

    def test_anonymous_batch_and_retry_idempotence(self):
        batch = {'events': [self.event(), self.event('goods_click', goods_id=1)]}
        self.assertEqual(self.client.post('/tracking/events', json=batch).json()['accepted'], 2)
        self.assertEqual(self.client.post('/tracking/events', json=batch).json()['accepted'], 0)
        self.assertEqual(self.db.query(TrackingEvent).count(), 2)

    def test_cannot_forge_server_success_or_identity(self):
        for values in [{'event_type': 'order_created'}, {'event_type': 'add_to_cart'}, {'user_id': 1}, {'order_id': 2}, {'source': 'server'}]:
            self.assertEqual(self.client.post('/tracking/events', json={'events': [self.event(**values)]}).status_code, 422)

    def test_path_strips_queries_and_personal_details(self):
        events = [self.event(path='/goods/1?phone=private'), self.event(path='/user/orders/99?token=secret'), self.event(path='/phone/private')]
        collect(self.db, TrackingBatch(events=events).events)
        paths = {row.path for row in self.db.query(TrackingEvent).all()}
        self.assertEqual(paths, {'/goods/:id', '/user/orders/:id', '/other'})

    def test_payload_limits_and_missing_goods(self):
        for events in [[], [self.event()] * 41, [self.event('goods_view')], [self.event(visitor_id='invalid')]]:
            self.assertEqual(self.client.post('/tracking/events', json={'events': events}).status_code, 422)
        self.assertEqual(self.client.post('/tracking/events', content='x' * 24001).status_code, 413)

    def test_admin_only_and_date_validation(self):
        self.assertEqual(self.client.get('/admin/analytics/traffic').status_code, 401)
        self.assertEqual(self.client.get('/admin/analytics/traffic', headers=self.user).status_code, 401)
        self.assertEqual(self.client.get('/admin/analytics/traffic?start_date=2026-01-02&end_date=2026-01-01', headers=self.admin).status_code, 422)
        self.assertEqual(self.client.get('/admin/analytics/traffic', headers=self.admin).status_code, 200)

    def test_beijing_boundary_zero_fill_and_unique_visitors(self):
        for offset in [-1, 0, 20, 86400]:
            self.add('page_view', offset)
        data = overview(self.db, self.period)
        self.assertEqual((data['pv'], data['uv'], data['sessions']), (2, 1, 1))
        self.assertEqual(data['trend'], [{'date': str(today()), 'pv': 2, 'uv': 1}])

    def test_ordered_funnel_excludes_skips_and_reversed_paths(self):
        for offset, kind in enumerate(['page_view', 'goods_view', 'add_to_cart', 'checkout_view', 'order_created']):
            self.add(kind, offset)
        other = str(uuid4())
        for offset, kind in enumerate(['page_view', 'add_to_cart', 'goods_view', 'checkout_view', 'order_created']):
            self.add(kind, offset, other)
        self.assertEqual([row['sessions'] for row in overview(self.db, self.period)['funnel']], [2, 2, 1, 1, 1])

    def test_goods_ranking_uses_database_name(self):
        collect(self.db, TrackingBatch(events=[self.event('goods_view', goods_id=1)]).events)
        self.assertEqual(overview(self.db, self.period)['goods'][0]['name'], '真实测试商品')

    def test_successful_cart_only_and_failure_isolation(self):
        with patch('app.service.tracking_service.SessionLocal', self.factory):
            response = self.client.post('/cart', json={'goods_id': 1, 'spec': '标准', 'quantity': 1}, headers=self.user)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.client.post('/cart', json={'goods_id': 1, 'spec': '标准', 'quantity': 99}, headers=self.user).status_code, 400)
        row = self.db.query(TrackingEvent).one()
        self.assertEqual((row.event_type, row.source, row.goods_id, row.path), ('add_to_cart', 'server', 1, '/goods/:id'))
        with patch('app.service.tracking_service.SessionLocal', side_effect=RuntimeError('offline')):
            self.assertEqual(self.client.post('/cart', json={'goods_id': 1, 'spec': '标准', 'quantity': 1}, headers=self.user).status_code, 200)

    def test_order_success_retries_and_missing_headers(self):
        request = Request({'type': 'http', 'headers': [(key.lower().encode(), value.encode()) for key, value in self.user.items()]})
        with patch('app.service.tracking_service.SessionLocal', self.factory):
            record_success(request, 'order_created', order_id=100)
            record_success(request, 'order_created', order_id=100)
            record_success(Request({'type': 'http', 'headers': []}), 'order_created', order_id=101)
        self.assertEqual(self.db.query(TrackingEvent).count(), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
