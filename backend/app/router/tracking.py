from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.tracking import TrackingBatch
from app.service.tracking_service import collect


router = APIRouter(prefix="/tracking", tags=["前台行为埋点"])


@router.post("/events")
async def track_events(request: Request, db: Session = Depends(get_db)):
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > 24000:
            raise HTTPException(413, "埋点批次过大")
    try:
        batch = TrackingBatch.model_validate_json(content)
    except ValueError:
        raise HTTPException(422, "埋点数据格式无效")
    return {"accepted": collect(db, batch.events)}
