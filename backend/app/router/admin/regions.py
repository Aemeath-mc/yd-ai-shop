from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.regions import RegionCreate, RegionUpdate, RegionOut, RegionListOut
from app.service import region_service
from app.utils.deps import get_current_admin

router = APIRouter(prefix="/admin/regions", tags=["admin/regions"], dependencies=[Depends(get_current_admin)])


@router.get("", response_model=RegionListOut)
def read_regions(keyword: str | None = Query(None, max_length=50), db: Session = Depends(get_db)):
    """1. 过滤名称；2. 查树并保留匹配节点的祖先；3. 返回省市区三级树。"""
    return region_service.list_regions(db, keyword)


@router.get("/{region_id}", response_model=RegionOut)
def read_region(region_id: int, db: Session = Depends(get_db)):
    return region_service.require_region(db, region_id)


@router.post("", response_model=RegionOut, status_code=201)
def create_regions(data: RegionCreate, db: Session = Depends(get_db)):
    """1. 过滤名称和上级；2. 校验三级深度及唯一代码后入库；3. 返回记录。"""
    return region_service.save_region(db, data)


@router.post("/{region_id}/update", response_model=RegionOut)
def update_regions(region_id: int, data: RegionUpdate, db: Session = Depends(get_db)):
    """1. 过滤编号及表单；2. 防止环和超深，同步子树层级；3. 返回记录。"""
    return region_service.save_region(db, data, region_id)


@router.post("/{region_id}/delete")
def delete_regions(region_id: int, db: Session = Depends(get_db)):
    """1. 获取编号；2. 无下级才删除；3. 返回删除结果。"""
    return region_service.delete_region(db, region_id)
