from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user import AppUser
from app.schemas.storefront_user import UserRegisterIn
from app.utils.security import ACCESS_TOKEN_EXPIRE_MINUTES, create_user_access_token, hash_password, verify_password


def serialize_user(user: AppUser) -> dict:
    return {"id": user.id, "username": user.username, "nickname": user.nickname,
            "phone": user.phone, "avatar": user.avatar, "balance": user.balance,
            "enabled": user.enabled, "create_time": user.create_time}


def login(db: Session, username: str, password: str) -> dict:
    user = db.query(AppUser).filter(AppUser.username == username).first()
    if not user or not user.enabled or not verify_password(password, user.password):
        raise HTTPException(401, "账号或密码错误")
    user.last_login_time = datetime.now()
    db.commit()
    return {"token": create_user_access_token(user.id), "token_type": "Bearer", "user": serialize_user(user),
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60}


def register(db: Session, data: UserRegisterIn) -> dict:
    if db.query(AppUser.id).filter(AppUser.username == data.username).first():
        raise HTTPException(400, "用户名已存在")
    if data.phone and db.query(AppUser.id).filter(AppUser.phone == data.phone).first():
        raise HTTPException(400, "手机号已存在")
    user = AppUser(username=data.username, password=hash_password(data.password), nickname=data.nickname,
                   phone=data.phone, balance=0, enabled=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_user_access_token(user.id), "token_type": "Bearer", "user": serialize_user(user)}
