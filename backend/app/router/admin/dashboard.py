from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.dashboard import DashboardOut
from app.service.dashboard_service import overview
from app.utils.deps import get_current_admin

router = APIRouter(prefix="/admin/dashboard", tags=["admin/dashboard"], dependencies=[Depends(get_current_admin)])


@router.get("", response_model=DashboardOut)
def read_dashboard(db: Session = Depends(get_db)):
    """1. 无参数，按东八区自然日；2. 统计有效订单和近七天销售，排除取消退款；3. 返回看板。"""
    return overview(db)
