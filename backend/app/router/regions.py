from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.regions import Region

router = APIRouter(prefix="/regions", tags=["regions"])


@router.get("")
def read_regions(parent_id: int | None = Query(None, gt=0), db: Session = Depends(get_db)):
    rows = db.query(Region).filter(Region.is_enabled.is_(True))
    if parent_id is None:
        rows = rows.filter(Region.level == 1)
    else:
        rows = rows.filter(Region.parent_id == parent_id)
    return [{"id": row.id, "name": row.name, "parent_id": row.parent_id, "level": row.level}
            for row in rows.order_by(Region.sort, Region.id).all()]
