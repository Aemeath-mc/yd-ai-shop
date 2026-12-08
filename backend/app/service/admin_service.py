from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.utils.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    verify_password,
)
from app.models.admin import Admin


def login(db: Session, username: str, password: str) -> dict:
    """管理员登录。

    流程对应路由注释：
      1. 按用户名查是否已存在 -> 不存在报错
      2. 密码明文与数据库哈希对比 -> 不一致报错，一致则登录成功
      3. 返回数据，管理员唯一标识用 JWT 加密（签名）后下发
    """

    # 1. 按用户名查库
    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin:
        # 注意：账号不存在与密码错误返回同一提示，避免被人枚举出哪些账号真实存在
        raise HTTPException(status_code=401, detail="账号或密码错误")

    if not admin.enabled:
        raise HTTPException(status_code=403, detail="该账号已被禁用，请联系超级管理员")

    # 2. 密码对比：数据库存的是 bcrypt 哈希，用 verify_password 校验明文
    if not verify_password(password, admin.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")

    # 登录成功，顺手记一下最后登录时间
    admin.last_login_time = datetime.now()
    db.commit()
    db.refresh(admin)

    # 3. 签发 JWT，sub 里放管理员 id（唯一标识），不要把密码等敏感信息放进 payload
    token = create_access_token(admin.id)

    return {
        "token": token,
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "admin": {
            "id": admin.id,
            "username": admin.username,
            "nickname": admin.nickname,
            "avatar": admin.avatar,
        },
    }
