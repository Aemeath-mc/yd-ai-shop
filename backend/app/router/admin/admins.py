from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.admin import AdminLoginIn, AdminLoginOut
from app.service import admin_service

router = APIRouter(prefix="/admins", tags=["admins"])


@router.post("/login", response_model=AdminLoginOut)
def read_login(login_in: AdminLoginIn, db: Session = Depends(get_db)):
    # 获取过滤参数 用户名 至少4个字符、密码 至少6个字符
    #   -> 交给 AdminLoginIn 校验，不合法 FastAPI 直接返回 422
    # 操作数据库 + 1 按用户名查 / 2 密码哈希对比 + 返回 JWT
    #   -> 全部收在 service 层，路由只负责接参和返回
    return admin_service.login(db, login_in.username, login_in.password)
