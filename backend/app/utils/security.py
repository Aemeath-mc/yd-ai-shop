import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

# JWT 配置：生产环境务必通过环境变量覆盖密钥（HS256 要求密钥不少于 32 字节）
JWT_SECRET = os.getenv("JWT_SECRET", "yd-ai-shop-dev-secret-please-change-in-production")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))  # 默认 1 天


def hash_password(plain: str) -> str:
    """明文密码 -> bcrypt 哈希（建号/改密时用）。"""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """明文与数据库里的哈希对比，哈希格式异常时返回 False 而不是抛错。"""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(admin_id: int) -> str:
    """签发 JWT，sub 放管理员唯一标识。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(admin_id),
        "role": "admin",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_user_access_token(user_id: int) -> str:
    """签发前台用户令牌，与管理员令牌使用不同角色标记。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": "user",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """解析并校验 JWT，过期或签名不对会抛 jwt.PyJWTError。"""
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
