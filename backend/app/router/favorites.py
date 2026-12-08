from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.favorite import FavoriteIn, FavoriteListOut
from app.service.favorite_service import FavoriteService
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/favorites", tags=["favorites"])


@router.get("", response_model=FavoriteListOut)
def read_favorites(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return FavoriteService(db).list(user.id)


@router.post("")
def add_favorite(data: FavoriteIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return FavoriteService(db).add(user.id, data.goods_id)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{goods_id}/delete")
def remove_favorite(goods_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    return FavoriteService(db).remove(user.id, goods_id)
