from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.user import AppUser
from app.schemas.user import UserCreateIn, UserUpdateIn
from app.utils.security import hash_password


def _escape_like(keyword: str) -> str:
    """转义 LIKE 的通配符，避免用户输入 % 或 _ 时把整张表都捞出来。"""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_users(
    db: Session, page: int = 1, limit: int = 10, keyword: str | None = None
) -> dict:
    """用户列表：分页 + 用户名/昵称模糊搜索。

    流程对应路由注释：
      1. 按分页、每页条数、关键词（用户名或昵称）查询当前页数据
      2. 同样的关键词条件统计总条数
      3. 一起返回，前端据此算总页数
    """
    query = db.query(AppUser)

    # 1. 关键词条件：用户名 OR 昵称 模糊匹配，空字符串视为没传
    keyword = (keyword or "").strip()
    if keyword:
        pattern = f"%{_escape_like(keyword)}%"
        query = query.filter(
            or_(
                AppUser.username.ilike(pattern, escape="\\"),
                AppUser.nickname.ilike(pattern, escape="\\"),
            )
        )

    # 2. 总数要在分页之前统计，否则拿到的是当前页条数
    total = query.count()

    # 3. 分页取数：新注册的排前面
    items = (
        query.order_by(AppUser.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {"total": total, "page": page, "limit": limit, "items": items}


def create_user(db: Session, user_in: UserCreateIn) -> AppUser:
    """新增前台用户。

    流程对应路由注释：
      1. 【必查】登录账号是否存在 -> 存在报错
      2. 【选查】传了手机号就查手机号是否被占用 -> 存在报错
      3. 插入数据库
      4. 返回新用户（password 已哈希，返回时由 UserOut 过滤掉）
    """

    # 1. 账号必查
    if db.query(AppUser.id).filter(AppUser.username == user_in.username).first():
        raise HTTPException(status_code=400, detail=f"登录账号「{user_in.username}」已存在")

    # 2. 手机号选查：只有传了才查，没填就跳过
    if user_in.phone and db.query(AppUser.id).filter(AppUser.phone == user_in.phone).first():
        raise HTTPException(status_code=400, detail=f"手机号「{user_in.phone}」已被使用")

    # 3. 落库：密码先哈希，余额给默认 0
    user = AppUser(
        username=user_in.username,
        password=hash_password(user_in.password),
        nickname=user_in.nickname,
        phone=user_in.phone,
        avatar=user_in.avatar,
        balance=0,
        enabled=user_in.enabled,
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        # 并发下两个请求同时通过了上面的查重，靠数据库唯一约束兜底
        db.rollback()
        raise HTTPException(status_code=400, detail="登录账号或手机号已存在")

    db.refresh(user)

    # 4. 返回新用户
    return user


def delete_user(db: Session, user_id: int) -> dict:
    """按用户编号删除用户。

    流程对应路由注释：
      1. 先看该用户下有没有订单（订单是财务数据，不能跟着用户一起消失）
         -> 有订单就不允许删，提示改为禁用
      2. 没有订单则直接删除
      3. 返回结果
    """

    user = db.query(AppUser).filter(AppUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 1. 有订单就拦下来：orders.user_id 外键是 ON DELETE SET NULL，
    #    硬删不会报错，但订单会失去归属人，对账时查不清是谁买的
    order_count = db.query(Order.id).filter(Order.user_id == user_id).count()
    if order_count:
        raise HTTPException(
            status_code=400,
            detail=f"该用户下有 {order_count} 笔订单，不能直接删除，请改为禁用",
        )

    # 2. 无订单，直接删
    db.delete(user)
    db.commit()

    # 3. 返回结果
    return {"message": "删除成功", "id": user_id}


def update_user(db: Session, user_id: int, user_in: UserUpdateIn) -> AppUser:
    """按用户编号修改用户。

    流程对应路由注释：
      1. 按用户ID查询数据库 -> 不存在报错
      2. 更新数据库（密码不传则不改）
      3. 返回更新后的用户
    """

    # 1. 先确认用户存在
    user = db.query(AppUser).filter(AppUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    # exclude_unset 只拿前端真正传了的字段，没传的不会覆盖原值
    data = user_in.model_dump(exclude_unset=True)

    # 2-1 账号：传了且跟别人重名才报错，改成自己原来的值不算重复
    new_username = data.get("username")
    if new_username and new_username != user.username:
        duplicated = (
            db.query(AppUser.id)
            .filter(AppUser.username == new_username, AppUser.id != user_id)
            .first()
        )
        if duplicated:
            raise HTTPException(status_code=400, detail=f"登录账号「{new_username}」已存在")
        user.username = new_username

    # 2-2 手机号：同上，查重时排除自己；显式传 null 表示清空
    if "phone" in data:
        new_phone = data["phone"]
        if new_phone and new_phone != user.phone:
            duplicated = (
                db.query(AppUser.id)
                .filter(AppUser.phone == new_phone, AppUser.id != user_id)
                .first()
            )
            if duplicated:
                raise HTTPException(status_code=400, detail=f"手机号「{new_phone}」已被使用")
        user.phone = new_phone

    # 2-3 密码：不传 / 传空串都表示不改，传了才重新哈希
    new_password = data.get("password")
    if new_password:
        user.password = hash_password(new_password)

    # 2-4 昵称、头像：传 null 即清空
    for field in ("nickname", "avatar"):
        if field in data:
            setattr(user, field, data[field])

    # 2-5 启用状态：只有明确传了 true/false 才动
    if data.get("enabled") is not None:
        user.enabled = data["enabled"]

    # update_time 没有数据库触发器，由应用层维护
    user.update_time = datetime.now()

    try:
        db.commit()
    except IntegrityError:
        # 并发下查重可能被穿透，靠唯一约束兜底
        db.rollback()
        raise HTTPException(status_code=400, detail="登录账号或手机号已存在")

    db.refresh(user)

    # 3. 返回更新后的用户
    return user
