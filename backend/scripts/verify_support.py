import io
import hashlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import Base, get_db
from app.models.admin import Admin
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.support import SupportAudit, SupportEvent, SupportGrant, SupportJob, SupportMessage, SupportSession
from app.models.support_knowledge import KnowledgeJob, SupportChunk, SupportDocument, SupportVersion
from app.models.user import AppUser
from app.router.support import router as user_router
from app.router.admin.support import router as admin_router
from app.router.admin.support_knowledge import router as kb_router
from app.schemas.support import MessageIn, StateIn
from app.service import support_ingestion_service as ingestion
from app.service import support_rag_service as rag
from app.service.support_agent import order_cards
from app.service.support_rag_service import references_valid, usable
from app.service.support_service import change_state, create_session, explicit_handoff, own, send_admin, send_user
from app.utils import support_config as config
from app.utils.security import create_access_token, create_user_access_token
from app.workers.support_ai_worker import tick
from app.workers.support_kb_worker import tick as kb_tick
from scripts.support_maintenance import restore_original


class SupportChecks(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models = [AppUser, Admin, Order, OrderItem, SupportAudit, SupportEvent, SupportGrant, SupportJob, SupportMessage,
                  SupportSession, KnowledgeJob, SupportChunk, SupportDocument, SupportVersion]
        Base.metadata.create_all(self.engine, tables=[model.__table__ for model in models])
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        self.db.add_all([AppUser(id=1, username="buyer", password="unused"), AppUser(id=2, username="other", password="unused"),
                         Admin(id=1, username="support", password="unused"), Admin(id=2, username="support2", password="unused"),
                         Admin(id=3, username="no_permission", password="unused")])
        for admin_id in [1, 2]:
            self.db.add(SupportGrant(admin_id=admin_id, capability="support.agent"))
        self.db.add(SupportGrant(admin_id=1, capability="support.kb.manage"))
        self.db.add(SupportGrant(admin_id=1, capability="support.kb.publish"))
        self.db.commit()
        self.session = create_session(self.db, 1)
        self.temporary = tempfile.TemporaryDirectory()
        self.directory_patch = patch.object(config, "UPLOAD_DIR", Path(self.temporary.name))
        self.directory_patch.start()
        self.addCleanup(self.directory_patch.stop)
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        app = FastAPI()
        app.include_router(user_router)
        app.include_router(admin_router)
        app.include_router(kb_router)
        def override_db():
            with self.factory() as db:
                yield db
        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        self.user_headers = {"Authorization": "Bearer " + create_user_access_token(1)}
        self.admin_headers = {"Authorization": "Bearer " + create_access_token(1)}

    def data(self, content, key="message-0001", version=1):
        return MessageIn(content=content, client_message_id=key, expected_version=version)

    def waiting(self):
        send_user(self.db, self.session["id"], 1, self.data("人工"))
        self.db.expire_all()
        return self.db.get(SupportSession, self.session["id"])

    def version(self):
        uploaded = ingestion.upload(self.db, "policy.txt", "测试知识：客服支持查询订单。".encode(), "测试知识", "服务", "all", "测试资料", 1)
        return self.db.get(SupportVersion, uploaded["version_id"])

    def test_active_session_is_idempotent(self):
        self.assertEqual(create_session(self.db, 1)["id"], self.session["id"])

    def test_session_ownership(self):
        with self.assertRaises(HTTPException):
            own(self.db, self.session["id"], user_id=2)

    def test_send_retry_is_idempotent(self):
        first = send_user(self.db, self.session["id"], 1, self.data("订单"))
        second = send_user(self.db, self.session["id"], 1, self.data("订单"))
        self.assertEqual(first["message"]["id"], second["message"]["id"])
        self.assertEqual(self.db.query(SupportJob).count(), 1)

    def test_manual_handoff_without_model(self):
        row = self.waiting()
        self.assertEqual(row.state, "waiting")
        self.assertEqual(self.db.query(SupportJob).count(), 0)

    def test_negative_manual_request(self):
        self.assertFalse(explicit_handoff("不要转人工"))
        self.assertTrue(explicit_handoff("请转人工客服"))

    def test_queue_message_does_not_create_ai_job(self):
        row = self.waiting()
        send_user(self.db, row.id, 1, self.data("我可以继续留言吗", "message-0002", row.version))
        self.assertEqual(self.db.query(SupportJob).count(), 0)

    def test_only_one_agent_accepts(self):
        row = self.waiting()
        change_state(self.db, row.id, 1, "accept", StateIn(expected_version=2))
        with self.assertRaises(HTTPException):
            change_state(self.db, row.id, 2, "accept", StateIn(expected_version=2))

    def test_wrong_agent_cannot_send(self):
        row = self.waiting()
        change_state(self.db, row.id, 1, "accept", StateIn(expected_version=2))
        with self.assertRaises(HTTPException):
            send_admin(self.db, row.id, 2, self.data("越权", version=3))

    def test_end_then_new_session(self):
        row = self.waiting()
        accepted = change_state(self.db, row.id, 1, "accept", StateIn(expected_version=2))
        change_state(self.db, row.id, 1, "end", StateIn(expected_version=accepted["version"]))
        with self.assertRaises(HTTPException):
            send_user(self.db, row.id, 1, self.data("迟到", "message-0002", 4))
        self.db.rollback()
        self.assertNotEqual(create_session(self.db, 1)["id"], row.id)

    def test_inflight_ai_is_suppressed_after_handoff(self):
        send_user(self.db, self.session["id"], 1, self.data("订单"))
        def runner(db, session, message):
            with self.factory() as other:
                from app.service.support_service import handoff_locked
                row = own(other, session.id, user_id=1, lock=True)
                handoff_locked(other, row)
                other.commit()
            return {"reply": "这条回答不应出现", "refs": []}
        tick(self.factory, runner)
        self.db.expire_all()
        self.assertEqual(self.db.query(SupportMessage).filter_by(sender_type="ai").count(), 0)
        self.assertEqual(self.db.query(SupportJob).first().status, "cancelled")

    def test_expired_ai_lease_recovers(self):
        send_user(self.db, self.session["id"], 1, self.data("订单"))
        job = self.db.query(SupportJob).first()
        job.status, job.lease_until = "running", datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        tick(self.factory, lambda *args: {"reply": "已恢复", "refs": []})
        self.db.expire_all()
        self.assertEqual(self.db.query(SupportJob).first().status, "done")

    def test_order_query_never_returns_other_user(self):
        self.db.add_all([Order(id=1, user_id=1, order_no="OWN", pay_amount=10), Order(id=2, user_id=2, order_no="OTHER", pay_amount=100)])
        self.db.commit()
        self.assertEqual(order_cards(self.db, 1, {})[0]["order_no"], "OWN")
        self.assertEqual(order_cards(self.db, 1, {"order_no": "OTHER"}), [])

    def test_upload_is_offline_and_durable(self):
        version = self.version()
        self.assertTrue(ingestion.safe_path(version.storage_key).is_file())
        self.assertEqual(self.db.query(KnowledgeJob).first().status, "queued")

    def test_draft_cannot_be_used_online(self):
        version = self.version()
        self.assertFalse(usable(self.db.get(SupportDocument, version.document_id), version))

    def test_unindexed_version_cannot_publish(self):
        version = self.version()
        with self.assertRaises(HTTPException):
            ingestion.publish(self.db, version.id, 0, 1)

    def test_empty_published_search_does_not_call_embedding_service(self):
        self.version()
        with patch.object(rag, 'collection_check', side_effect=AssertionError), patch.object(rag, 'embeddings', side_effect=AssertionError):
            self.assertEqual(rag.search(self.db, '客服'), [])

    def test_quota_preserves_source_and_limits_preview_to_selected_version(self):
        version = self.version()
        response = Mock(status_code=400)
        response.json.return_value = {'error': {'code': 'AllocationQuota.FreeTierOnly'}}
        with patch.object(config, 'DASHSCOPE_API_KEY', 'unit-test'), patch.object(rag, 'collection_check'), patch.object(rag.httpx, 'post', return_value=response):
            self.assertTrue(kb_tick(self.factory))
            self.assertFalse(kb_tick(self.factory))
        self.db.expire_all()
        job = self.db.query(KnowledgeJob).filter_by(version_id=version.id).one()
        self.assertEqual((job.status, job.attempts, version.index_status), ('failed', 1, 'failed'))
        self.assertIn('额度', job.error)
        self.assertTrue(ingestion.safe_path(version.storage_key).is_file())
        self.assertEqual(self.db.query(SupportChunk).filter_by(version_id=version.id).count(), 1)
        path = '/admin/support/knowledge/search-test'
        query = {'mode': 'text', 'question': '怎么查询订单', 'version_id': version.id}
        with patch.object(rag, 'embeddings', side_effect=AssertionError):
            result = self.client.post(path, headers=self.admin_headers, json=query).json()
            self.assertEqual(result['mode'], 'text')
            self.assertEqual([item['version_id'] for item in result['items']], [version.id])
            other = self.version()
            self.assertEqual(self.client.post(path, headers=self.admin_headers, json={**query, 'version_id': other.id}).json()['items'], [])
            self.assertEqual(self.client.post(path, headers=self.user_headers, json=query).status_code, 401)
            self.assertEqual(self.client.post(path, headers=self.admin_headers, json={**query, 'version_id': None}).status_code, 422)
            self.assertEqual(self.client.post(path, headers=self.admin_headers, json={**query, 'mode': 'vector'}).status_code, 422)
        self.assertEqual(self.client.post(f'/admin/support/knowledge/jobs/{job.id}/retry', headers=self.admin_headers).status_code, 200)
        self.db.expire_all()
        self.assertEqual(job.status, 'queued')

    def test_restore_original_checks_checksum_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / 'uploads').mkdir()
            original = source / 'uploads' / 'test.txt'
            info = {'id': 'test', 'storage_key': 'test.txt', 'size': 5, 'sha256': hashlib.sha256(b'valid').hexdigest()}
            with self.assertRaises(ValueError):
                restore_original(source, info)
            original.write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                restore_original(source, info)
            original.write_bytes(b'valid')
            restore_original(source, info)
            restore_original(source, info)
            destination = ingestion.safe_path('test.txt')
            self.assertEqual(destination.read_bytes(), b'valid')
            destination.write_bytes(b'local')
            with self.assertRaises(ValueError):
                restore_original(source, info)
            self.assertEqual(destination.read_bytes(), b'local')

    def test_disable_invalidates_grounding(self):
        version = self.version()
        version.index_status, version.model_fingerprint = "ready", config.FINGERPRINT
        self.db.commit()
        ingestion.publish(self.db, version.id, 0, 1)
        document = self.db.get(SupportDocument, version.document_id)
        refs = [{"document_id": document.id, "version_id": version.id, "revision": document.revision}]
        self.assertTrue(references_valid(self.db, refs))
        document.enabled = False
        self.db.commit()
        self.assertFalse(references_valid(self.db, refs))

    def test_parse_chunks_with_stable_ids(self):
        version = self.version()
        first = ingestion.parse_file(version)[1]
        second = ingestion.parse_file(version)[1]
        self.assertEqual(first[0].id, second[0].id)

    def test_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            ingestion.safe_path("../../secrets.txt")

    def test_invalid_upload_rejected(self):
        with self.assertRaises(HTTPException):
            ingestion.upload(self.db, "fake.pdf", b"not a pdf", "fake", "", "all", "", 1)

    def test_anonymous_cannot_read_chat(self):
        self.assertEqual(self.client.get('/support/sessions/current').status_code, 401)

    def test_unprivileged_admin_rejected(self):
        response = self.client.get('/admin/support/sessions', headers={"Authorization": "Bearer " + create_access_token(3)})
        self.assertEqual(response.status_code, 403)

    def test_user_cannot_access_admin_kb(self):
        self.assertEqual(self.client.get('/admin/support/knowledge/documents', headers=self.user_headers).status_code, 401)

    def test_events_are_durable_and_sequenced(self):
        self.waiting()
        events = self.db.query(SupportEvent).order_by(SupportEvent.id).all()
        self.assertGreaterEqual(len(events), 4)
        messages = self.db.query(SupportMessage).order_by(SupportMessage.seq).all()
        self.assertEqual([message.seq for message in messages], list(range(1, len(messages) + 1)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
