from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.banner import BannerOut
from app.service import banner_service

router = APIRouter(prefix="/banners", tags=["banners"])


@router.get("", response_model=list[BannerOut])
def read_banners(db: Session = Depends(get_db)):
    # 1. 获取参数：无入参，前台首页轮播只展示已启用的记录。
    # 2. 操作数据库：交给 service 筛选 is_enabled=True，按 sort、id 升序查询。
    # 3. 返回数据：轮播列表，包含图片地址、跳转链接、排序等字段，供首页轮播渲染。
    return banner_service.list_enabled_banners(db)
