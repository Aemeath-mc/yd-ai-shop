from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.storefront_user import UserAuthOut, UserLoginIn, UserRegisterIn, UserOut
from app.service import storefront_user_service
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/login", response_model=UserAuthOut)
def login(data: UserLoginIn, db: Session = Depends(get_db)):
    return storefront_user_service.login(db, data.username, data.password)


@router.post("/register", response_model=UserAuthOut, status_code=201)
def register(data: UserRegisterIn, db: Session = Depends(get_db)):
    return storefront_user_service.register(db, data)


@router.get("/me", response_model=UserOut)
def me(user=Depends(get_current_user)):
    return user
