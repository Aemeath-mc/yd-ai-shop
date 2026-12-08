from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.category import CategoryCreateIn, CategoryUpdateIn, CategoryOut, CategoryListOut
from app.service import category_service
from app.utils.deps import get_current_admin

router = APIRouter(prefix="/admin/categories", tags=["admin/categories"], dependencies=[Depends(get_current_admin)])


@router.get("", response_model=CategoryListOut)
def read_categories(db: Session = Depends(get_db)):
    """1. 无分页参数；2. 按 sort/id 查询并组装 children；3. 返回两级分类树。"""
    return category_service.list_categories(db)


@router.post("", response_model=CategoryOut, status_code=201)
def create_categories(data: CategoryCreateIn, db: Session = Depends(get_db)):
    """1. 过滤名称、上级、图片、属性；2. 校验一级上级并入库；3. 返回新增记录。"""
    return category_service.save_category(db, data)


@router.post("/{category_id}/update", response_model=CategoryOut)
def update_categories(category_id: int, data: CategoryUpdateIn, db: Session = Depends(get_db)):
    """1. 过滤编号与表单；2. 复用层级校验，一级清空筛选属性；3. 返回更新记录。"""
    return category_service.save_category(db, data, category_id)


@router.post("/{category_id}/delete")
def delete_categories(category_id: int, db: Session = Depends(get_db)):
    """1. 获取编号；2. 检查子分类和商品后删除；3. 返回删除结果。"""
    return category_service.delete_category(db, category_id)
