from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.category import CategoryListOut
from app.service import category_service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=CategoryListOut, summary="查询商城分类导航")
def read_categories(db: Session = Depends(get_db)):
    """商城首页和商城公共头部共用，返回已启用的两级分类树。"""
    # 1. 获取参数：无入参，无需登录。
    # 2. 操作数据库：筛选已启用分类，按 sort、id 升序排列并组装 children。
    # 3. 返回数据：一级分类及其二级分类，包含名称、图片和编号，供导航展示和跳转。
    return category_service.list_categories(db, enabled_only=True)
