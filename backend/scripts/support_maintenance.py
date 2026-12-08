import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import SessionLocal
from app.models.support import SupportAudit, SupportEvent, SupportJob, SupportMessage, SupportSession
from app.models.support_knowledge import SupportChunk, SupportDocument, SupportVersion
from app.service.support_ingestion_service import safe_path
from app.utils import support_config as config


def serialize(row):
    return {column.name: getattr(row, column.name).isoformat() if isinstance(getattr(row, column.name), datetime)
            else getattr(row, column.name) for column in row.__table__.columns}


def restore_original(source, version):
    original = (source / 'uploads' / version['storage_key']).resolve()
    if not original.is_relative_to(source / 'uploads'):
        raise ValueError('非法备份原文路径')
    if not original.is_file() or original.stat().st_size != version['size']:
        raise ValueError(f"缺少备份原文或大小不符：{version['id']}")
    content = original.read_bytes()
    if hashlib.sha256(content).hexdigest() != version['sha256']:
        raise ValueError(f"备份原文校验失败：{version['id']}")
    destination = safe_path(version['storage_key'])
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() != version['sha256']:
            raise ValueError(f"本地原文冲突，未覆盖：{version['id']}")
        return
    with destination.open('xb') as output:
        output.write(content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup-dir', type=Path)
    parser.add_argument('--restore-knowledge', type=Path)
    parser.add_argument('--cleanup', action='store_true')
    arguments = parser.parse_args()
    if arguments.backup_dir:
        target = arguments.backup_dir.resolve()
        target.mkdir(parents=True, exist_ok=False)
        with SessionLocal() as db:
            manifest = {'model_fingerprint': config.FINGERPRINT, 'collection': config.COLLECTION,
                        'created_at': datetime.utcnow().isoformat(), 'documents': [], 'versions': [], 'chunks': []}
            documents = db.query(SupportDocument).filter(SupportDocument.deleted_at.is_(None)).order_by(SupportDocument.id).with_for_update().all()
            for document in documents:
                manifest['documents'].append(serialize(document))
                for version in db.query(SupportVersion).filter_by(document_id=document.id):
                    manifest['versions'].append(serialize(version))
                    original = safe_path(version.storage_key)
                    if original.exists():
                        destination = target / 'uploads' / version.storage_key
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(original, destination)
                    manifest['chunks'].extend(serialize(chunk) for chunk in db.query(SupportChunk).filter_by(version_id=version.id))
            (target / 'knowledge.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        print('知识原文、版本、切片和发布指针备份完成；向量可依据记录的模型重建。')
    elif arguments.restore_knowledge:
        source = arguments.restore_knowledge.resolve()
        manifest = json.loads((source / 'knowledge.json').read_text(encoding='utf-8'))
        if manifest['model_fingerprint'] != config.FINGERPRINT:
            raise ValueError('备份模型指纹不一致，先核验模型配置')
        with SessionLocal() as db:
            for data in manifest['documents']:
                existing = db.get(SupportDocument, data['id'])
                if existing:
                    continue
                data['created_at'] = datetime.fromisoformat(data['created_at'])
                if data.get('deleted_at'):
                    data['deleted_at'] = datetime.fromisoformat(data['deleted_at'])
                data['enabled'] = False
                data['active_version_id'] = None
                db.add(SupportDocument(**data))
            db.flush()
            for data in manifest['versions']:
                if db.get(SupportVersion, data['id']):
                    continue
                for key in ['created_at', 'valid_from', 'valid_to']:
                    if data.get(key):
                        data[key] = datetime.fromisoformat(data[key])
                restore_original(source, data)
                data['review_status'], data['index_status'] = 'draft', 'queued'
                data['model_fingerprint'] = None
                db.add(SupportVersion(**data))
                db.flush()
                from app.models.support_knowledge import KnowledgeJob
                db.add(KnowledgeJob(version_id=data['id']))
            db.commit()
        print('知识恢复完成；新恢复文档保持禁用，待向量重建和审核后发布。已有文档未覆盖。')
    elif arguments.cleanup:
        import os
        event_cutoff = datetime.utcnow() - timedelta(days=int(os.getenv('SUPPORT_EVENT_RETENTION_DAYS', '30')))
        chat_cutoff = datetime.utcnow() - timedelta(days=int(os.getenv('SUPPORT_CHAT_RETENTION_DAYS', '180')))
        with SessionLocal() as db:
            old = [row.id for row in db.query(SupportSession).filter(SupportSession.state == 'ended', SupportSession.ended_at < chat_cutoff).all()]
            if old:
                db.query(SupportJob).filter(SupportJob.session_id.in_(old)).delete(synchronize_session=False)
                db.query(SupportEvent).filter(SupportEvent.session_id.in_(old)).delete(synchronize_session=False)
                db.query(SupportMessage).filter(SupportMessage.session_id.in_(old)).delete(synchronize_session=False)
                db.query(SupportSession).filter(SupportSession.id.in_(old)).delete(synchronize_session=False)
                db.add(SupportAudit(action='retention.cleanup', target_id='ended_sessions', detail={'count': len(old)}))
            db.query(SupportEvent).filter(SupportEvent.created_at < event_cutoff).delete(synchronize_session=False)
            db.commit()
        print('到期事件和已结束历史清理完成')
    else:
        parser.error('请选择备份、知识恢复或到期清理操作')


if __name__ == '__main__':
    main()
