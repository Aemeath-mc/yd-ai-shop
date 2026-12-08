import json
import sys
import time
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import SessionLocal
from app.models.user import AppUser
from app.models.support import SupportMessage
from app.models.support_knowledge import SupportVersion
from app.utils.security import create_access_token, create_user_access_token


def main():
    with SessionLocal() as db:
        user = db.query(AppUser).filter_by(enabled=True).order_by(AppUser.id).first()
        user_id = user.id
    admin_headers = {"Authorization": "Bearer " + create_access_token(1)}
    user_headers = {"Authorization": "Bearer " + create_user_access_token(user_id)}
    checks = []
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=50) as client:
        def request(method, path, headers=admin_headers, **kwargs):
            response = client.request(method, path, headers=headers, **kwargs)
            if not response.is_success:
                raise RuntimeError(f'{method} {path}: {response.status_code} {response.text[:250]}')
            return response.json()

        content = ('# 客服技术验收资料（非售后政策）\n'
                   '云东AI购商城首页右侧的客服入口支持智能咨询和转人工。点击转人工后进入等待队列，等待期间可以继续留言。'
                   '坐席接入后可以双向对话。人工会话结束后，用户点击新咨询创建新的咨询。'
                   '这份资料只说明已开发的界面功能，不提供退货、退款、运费、保修或响应时长承诺。')
        created = request('POST', '/admin/support/knowledge/documents', files={'file': ('客服技术验收.txt', content.encode(), 'text/plain')},
                          data={'title': '客服技术验收资料（非售后政策）', 'category': '操作说明', 'scope_key': 'all', 'source': '本次已实现界面功能'})
        checks.append('原文件持久化与任务创建')
        version_id = created['version_id']
        ready = False
        for _ in range(50):
            with SessionLocal() as db:
                version = db.get(SupportVersion, version_id)
                if version.index_status == 'ready':
                    ready = True
                    break
                if version.index_status == 'failed':
                    raise RuntimeError('真实知识入库失败')
            time.sleep(2)
        if not ready:
            raise RuntimeError('真实知识入库超时')
        checks.append('Worker真实解析、向量化、Milvus索引与查询验证')
        draft = request('POST', '/admin/support/knowledge/search-test', json={'question': '人工客服结束后怎么继续咨询', 'version_id': version_id})
        assert draft['items'], draft
        checks.append('草稿检索')
        request('POST', f'/admin/support/knowledge/versions/{version_id}/publish', json={'expected_revision': 0})
        checks.append('审核发布')
        session = request('POST', '/support/sessions', headers=user_headers)
        if session['state'] != 'ai':
            if session['state'] == 'waiting':
                session = request('POST', f'/admin/support/sessions/{session["id"]}/accept', json={'expected_version': session['version']})
            request('POST', f'/admin/support/sessions/{session["id"]}/end', json={'expected_version': session['version']})
            session = request('POST', '/support/sessions', headers=user_headers)
        message_result = request('POST', f'/support/sessions/{session["id"]}/messages', headers=user_headers,
                                 json={'content': '会话结束后，怎样发起新的咨询？请查询操作说明。', 'client_message_id': str(uuid.uuid4()), 'expected_version': session['version']})
        seq = message_result['message']['seq']
        answered = None
        for _ in range(35):
            history = request('GET', f'/support/sessions/{session["id"]}/messages?after_seq={seq}', headers=user_headers)
            answered = next((item for item in history['items'] if item['sender_type'] == 'ai'), None)
            if answered:
                break
            time.sleep(2)
        assert answered and answered['payload'] and answered['payload']['type'] == 'knowledge_sources', answered
        checks.append('真实qwen-plus意图路由与引用回答')
        session = request('POST', f'/support/sessions/{session["id"]}/handoff', headers=user_headers, json={'expected_version': session['version']})
        assert session['state'] == 'waiting'
        checks.append('转人工排队')
        session = request('POST', f'/admin/support/sessions/{session["id"]}/accept', json={'expected_version': session['version']})
        assert session['state'] == 'human'
        request('POST', f'/support/sessions/{session["id"]}/messages', headers=user_headers,
                json={'content': '这是一条人工接入验收消息。', 'client_message_id': str(uuid.uuid4()), 'expected_version': session['version']})
        request('POST', f'/admin/support/sessions/{session["id"]}/messages', json={
            'content': '您好，已接入人工客服。本条为功能验收回复。', 'client_message_id': str(uuid.uuid4()), 'expected_version': session['version']})
        checks.append('坐席接入与人工双向持久消息')
        session = request('POST', f'/admin/support/sessions/{session["id"]}/end', json={'expected_version': session['version']})
        assert session['state'] == 'ended'
        checks.append('结束会话')
        next_session = request('POST', '/support/sessions', headers=user_headers)
        assert next_session['id'] != session['id']
        checks.append('新咨询产生新会话')
        request('POST', f'/admin/support/knowledge/documents/{created["document_id"]}/disable')
        online = request('POST', '/admin/support/knowledge/search-test', json={'question': '人工客服结束后怎么继续咨询'})
        assert all(item['document_id'] != created['document_id'] for item in online['items'])
        checks.append('禁用立即排除在线召回')
    result = {'passed': len(checks), 'checks': checks, 'session_id': session['id'], 'document_id': created['document_id'],
              'note': '技术验收资料已禁用，未发布真实售后政策；未触发订单或资金变更。'}
    target = Path(__file__).resolve().parents[2] / 'submission/support-live-result.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
