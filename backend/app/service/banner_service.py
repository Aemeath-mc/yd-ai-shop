from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.banner import Banner
from app.schemas.banner import BannerCreateIn, BannerUpdateIn


def list_enabled_banners(db: Session) -> list[Banner]:
    return (
        db.query(Banner)
        .filter(Banner.is_enabled.is_(True))
        .order_by(Banner.sort.asc(), Banner.id.asc())
        .all()
    )


def list_banners(db: Session, page: int = 1, limit: int = 10) -> dict:
    """轮播列表：按 sort 升序、再按 id 升序分页。

    流程对应路由注释：
      1. 按 sort 升序、id 升序分页查询
      2. 统计总条数，供底部分页使用
    """
    query = db.query(Banner)

    # 总数要在分页之前统计
    total = query.count()

    items = (
        query.order_by(Banner.sort.asc(), Banner.id.asc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {"total": total, "page": page, "limit": limit, "items": items}


def create_banner(db: Session, banner_in: BannerCreateIn) -> Banner:
    """新增轮播。

    流程对应路由注释：
      1. 图片 URL 必填、sort / is_enabled 默认值由 schema 与模型兜底
      2. 插入并提交
    """
    banner = Banner(
        image_url=banner_in.image_url,
        link_url=banner_in.link_url,
        sort=banner_in.sort,
        is_enabled=banner_in.is_enabled,
    )
    db.add(banner)
    db.commit()
    db.refresh(banner)
    return banner


def update_banner(db: Session, banner_id: int, banner_in: BannerUpdateIn) -> Banner:
    """修改轮播。

    流程对应路由注释：
      1. 按 id 查找，不存在则报错
      2. 覆盖对应列并提交（图片 URL 仍必填，其余不传则保持原值）
    """
    banner = db.query(Banner).filter(Banner.id == banner_id).first()
    if not banner:
        raise HTTPException(status_code=404, detail="轮播不存在")

    # 只拿前端真正传了的字段：没传就保持原值，传 null / "" 才是清空
    data = banner_in.model_dump(exclude_unset=True)

    banner.image_url = banner_in.image_url

    if "link_url" in data:
        banner.link_url = data["link_url"]

    if data.get("sort") is not None:
        banner.sort = data["sort"]
    if data.get("is_enabled") is not None:
        banner.is_enabled = data["is_enabled"]

    # update_time 没有数据库触发器，由应用层维护
    banner.update_time = datetime.now()

    db.commit()
    db.refresh(banner)
    return banner


def delete_banner(db: Session, banner_id: int) -> dict:
    """删除轮播。

    流程对应路由注释：
      1. 按 id 查找，不存在则报错
      2. 删除并提交
    """
    banner = db.query(Banner).filter(Banner.id == banner_id).first()
    if not banner:
        raise HTTPException(status_code=404, detail="轮播不存在")

    db.delete(banner)
    db.commit()
    return {"message": "删除成功", "id": banner_id}
