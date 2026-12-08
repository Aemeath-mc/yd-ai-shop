from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.user import AppUser
from app.utils.security import decode_access_token

user_bearer = HTTPBearer(auto_error=False, description="用户登录返回的 token")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(user_bearer),
    db: Session = Depends(get_db),
) -> AppUser:
    unauthorized = HTTPException(status_code=401, detail="请先登录", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or not credentials.credentials:
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("role") != "user":
            raise unauthorized
        user_id = int(payload.get("sub", "0"))
    except (PyJWTError, TypeError, ValueError):
        raise unauthorized
    user = db.query(AppUser).filter(AppUser.id == user_id, AppUser.enabled.is_(True)).first()
    if not user:
        raise unauthorized
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(user_bearer),
    db: Session = Depends(get_db),
) -> AppUser | None:
    if credentials is None:
        if request.headers.get("Authorization"):
            raise HTTPException(status_code=401, detail="登录凭证无效，请重新登录")
        return None
    return get_current_user(credentials, db)
