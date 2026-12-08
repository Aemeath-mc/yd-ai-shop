from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.user import UserCreateIn, UserOut, UserPageOut, UserUpdateIn
from app.service import user_service
from app.utils.deps import get_current_admin

# dependencies 挂在 router 上：这四个接口都需要登录，
# 同时让 Swagger 知道这里要 token，右上角才会冒出 Authorize 按钮
router = APIRouter(
    prefix="/admin/users",
    tags=["admin/users"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("", response_model=UserPageOut)
def read_users(
    page: int = Query(1, ge=1, description="第几页，从 1 开始"),
    limit: int = Query(10, ge=1, le=100, description="每页条数，最多 100"),
    keyword: str | None = Query(None, max_length=50, description="用户名或昵称，模糊匹配"),
    db: Session = Depends(get_db),
):
    # 获取过滤参数 分页、每页展示条数、搜索关键词
    #   -> Query 里限制：page >= 1、1 <= limit <= 100、关键词最长 50，
    #      越界直接 422，不用在业务里再判一遍
    # 操作数据库 + 模糊查询 + 统计总数
    #   -> 交给 service，路由只接参和返回
    return user_service.list_users(db, page=page, limit=limit, keyword=keyword)

@router.post("", response_model=UserOut, status_code=201)
def create_users(user_in: UserCreateIn, db: Session = Depends(get_db)):
    # 获取参数过滤 登录账号必须、密码必须、昵称、手机号、头像路径、启用状态
    #   -> 交给 UserCreateIn：账号 3-50 位字母数字下划线、密码 6-72 位、
    #      手机号 1[3-9] 开头 11 位、头像只收 http(s) 或 / 开头的地址，留空自动转 None
    # 操作数据库 + 查账号 / 查手机号 / 插入
    #   -> 全在 service，路由只接参和返回
    return user_service.create_user(db, user_in)

@router.post("/{user_id}/delete")
def delete_users(user_id: int, db: Session = Depends(get_db)):
    # 获取参数过滤 用户ID
    #   -> 路径参数 user_id: int，非数字直接 422
    # 操作数据库 + 判断订单 + 删除
    #   -> 交给 service：有订单拒绝删除并提示改用禁用，没订单才真删
    return user_service.delete_user(db, user_id)

@router.post("/{user_id}/update", response_model=UserOut)
def update_users(user_id: int, user_in: UserUpdateIn, db: Session = Depends(get_db)):
    # 获取参数过滤 用户ID、登录账号、密码、昵称、手机号、头像路径、启用状态（密码不传则不改）
    #   -> UserUpdateIn 全部选填：空字符串当没传，密码留空即不修改，
    #      账号/手机号格式校验与新增一致，头像仍只收 http(s) 或 / 开头
    # 操作数据库 + 查用户 / 查重（排除自己） / 更新
    #   -> 交给 service，路由只接参和返回
    return user_service.update_user(db, user_id, user_in)
