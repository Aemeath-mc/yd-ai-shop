from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.banner import BannerCreateIn, BannerOut, BannerPageOut, BannerUpdateIn
from app.service import banner_service
from app.utils.deps import get_current_admin

# 后台接口统一要登录，与 /admin/users 保持一致
router = APIRouter(
    prefix="/admin/banners",
    tags=["admin/banners"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("", response_model=BannerPageOut)
def read_banners(
    page: int = Query(1, ge=1, description="第几页，从 1 开始"),
    limit: int = Query(10, ge=1, le=100, description="每页条数，最多 100"),
    db: Session = Depends(get_db),
):
    # 获取参数：page、limit（表格底部分页）
    #   -> Query 限制 page >= 1、1 <= limit <= 100，越界直接 422
    # 操作数据库 + 排序分页 + 统计总数
    #   -> 交给 service：sort 升序、再 id 升序
    return banner_service.list_banners(db, page=page, limit=limit)


@router.post("", response_model=BannerOut, status_code=201)
def create_banners(banner_in: BannerCreateIn, db: Session = Depends(get_db)):
    # 获取参数：image_url（必填）、link_url、sort（默认 0）、is_enabled
    #   -> 交给 BannerCreateIn：图片 URL 必填且需 http(s):// 或 / 开头，
    #      sort 默认 0、is_enabled 默认 true，留空自动处理
    # 操作数据库 + 插入提交
    # 返回数据：新增后的轮播记录
    return banner_service.create_banner(db, banner_in)


@router.post("/{banner_id}/update", response_model=BannerOut)
def update_banners(
    banner_id: int, banner_in: BannerUpdateIn, db: Session = Depends(get_db)
):
    # 获取参数：路径 banner_id + 表单 image_url、link_url、sort、is_enabled
    # 操作数据库 + 查 exists + 覆盖字段
    #   -> 交给 service：不存在返回 404，图片 URL 仍必填，其余不传则不改
    # 返回数据：更新后的轮播记录
    return banner_service.update_banner(db, banner_id, banner_in)


@router.post("/{banner_id}/delete")
def delete_banners(banner_id: int, db: Session = Depends(get_db)):
    # 获取参数：路径 banner_id
    # 操作数据库 + 查找 + 删除
    #   -> 交给 service：不存在返回 404
    # 返回数据：删除成功提示
    return banner_service.delete_banner(db, banner_id)
