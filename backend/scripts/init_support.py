import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import Base, engine, SessionLocal
from app.models.admin import Admin
from app.models.support import SupportAudit, SupportEvent, SupportGrant, SupportJob, SupportMessage, SupportSession
from app.models.support_knowledge import KnowledgeJob, SupportChunk, SupportDocument, SupportVersion


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--grant-admin', type=int)
    parser.add_argument('--capabilities', default='support.agent,support.supervisor,support.kb.manage,support.kb.publish')
    arguments = parser.parse_args()
    tables = [SupportSession, SupportMessage, SupportJob, SupportEvent, SupportGrant, SupportAudit,
              SupportDocument, SupportVersion, SupportChunk, KnowledgeJob]
    if arguments.check:
        from sqlalchemy import inspect
        existing = set(inspect(engine).get_table_names())
        print({model.__tablename__: model.__tablename__ in existing for model in tables})
        return
    if not arguments.apply and not arguments.grant_admin:
        parser.error('请选择--check、--apply或--grant-admin')
    if arguments.apply:
        Base.metadata.create_all(engine, tables=[model.__table__ for model in tables])
    with SessionLocal() as db:
        admin = db.get(Admin, arguments.grant_admin) if arguments.grant_admin else None
        if arguments.grant_admin and (not admin or not admin.enabled):
            parser.error('目标管理员不存在或不可用')
        if admin:
            from app.utils.support_config import CAPABILITIES
            requested = set(arguments.capabilities.split(','))
            if not requested.issubset(CAPABILITIES):
                parser.error('包含无效客服权限')
            for capability in requested:
                if not db.query(SupportGrant).filter_by(admin_id=admin.id, capability=capability).first():
                    db.add(SupportGrant(admin_id=admin.id, capability=capability))
            db.add(SupportAudit(actor_id=admin.id, action='staff.grant', target_id=str(admin.id), detail={'capabilities': sorted(requested)}))
            db.commit()
    print("客服表与指定权限初始化完成，未修改现有业务表")


if __name__ == "__main__":
    main()
