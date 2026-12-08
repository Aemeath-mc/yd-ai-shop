from fastapi import Depends, HTTPException

from app.db.postgres import get_db
from app.models.support import SupportGrant
from app.utils.deps import get_current_admin


def capabilities(db, admin_id):
    return {row.capability for row in db.query(SupportGrant).filter_by(admin_id=admin_id)}


def require(*allowed):
    def dependency(admin=Depends(get_current_admin), db=Depends(get_db)):
        if not capabilities(db, admin.id).intersection(allowed):
            raise HTTPException(403, "没有该客服操作权限")
        return admin
    return dependency
