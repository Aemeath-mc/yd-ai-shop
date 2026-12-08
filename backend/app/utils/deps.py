"""路由依赖：登录校验。

Swagger 右上角那个 Authorize 按钮就是由这里的 HTTPBearer 注册出来的，
只有「被至少一个接口使用」时才会显示。
"""

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.models.admin import Admin
from app.utils.security import decode_access_token

# auto_error=False：没带 token 时由下面自己抛 401，方便统一错误文案
bearer_scheme = HTTPBearer(
    auto_error=False,
    description="粘贴 /admins/login 返回的 token（不用自己加 Bearer 前缀）",
)


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Admin:
    """从 Authorization: Bearer <token> 解出当前管理员。

    校验顺序：有没有带 token -> 签名/过期是否有效 -> 管理员是否还在且启用。
    """
    unauthorized = HTTPException(
        status_code=401,
        detail="登录已失效，请重新登录",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or not credentials.credentials:
        # 最常见的情况：Swagger 里没点 Authorize，请求头里根本没有 Authorization
        raise HTTPException(
            status_code=401,
            detail="请求未携带 token：先调 POST /admins/login 拿到 token，再点右上角 Authorize 填入",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except PyJWTError:
        # 签名不对、被篡改、已过期都会走到这里
        raise unauthorized

    if payload.get("role") != "admin":
        raise unauthorized
    admin_id = payload.get("sub")
    if not admin_id:
        raise unauthorized

    # token 有效不代表人还有效：可能已被删除或被禁用
    admin = db.query(Admin).filter(Admin.id == int(admin_id)).first()
    if not admin or not admin.enabled:
        raise unauthorized

    return admin
