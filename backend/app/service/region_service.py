from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.regions import Region


def require_region(db, region_id):
    region = db.get(Region, region_id)
    if not region:
        raise HTTPException(404, "区划不存在")
    return region


def list_regions(db, keyword=None):
    rows = db.query(Region).order_by(Region.sort, Region.id).all()
    by_id = {row.id: row for row in rows}
    visible = set(by_id)
    if keyword and keyword.strip():
        visible = set()
        for row in rows:
            if keyword.strip() in row.name:
                current = row
                while current and current.id not in visible:
                    visible.add(current.id)
                    current = by_id.get(current.parent_id)
    nodes = {row.id: {"id": row.id, "name": row.name, "parent_id": row.parent_id,
             "parent_name": by_id[row.parent_id].name if row.parent_id in by_id else None,
             "adcode": row.adcode, "level": row.level, "sort": row.sort,
             "is_enabled": row.is_enabled, "children": []} for row in rows if row.id in visible}
    roots = []
    for row in rows:
        if row.id not in nodes:
            continue
        if row.parent_id in nodes:
            nodes[row.parent_id]["children"].append(nodes[row.id])
        else:
            roots.append(nodes[row.id])
    return {"items": roots}


def save_region(db, data, region_id=None):
    region = require_region(db, region_id) if region_id else Region()
    rows = db.query(Region).all()
    by_id = {row.id: row for row in rows}
    children = {}
    for row in rows:
        children.setdefault(row.parent_id, []).append(row)
    parent = by_id.get(data.parent_id)
    if data.parent_id and not parent:
        raise HTTPException(400, "上级区划不存在")
    current = parent
    while current:
        if current.id == region_id:
            raise HTTPException(400, "上级不能是自己或自己的下级")
        current = by_id.get(current.parent_id)
    level = parent.level + 1 if parent else 1

    def height(node_id):
        return 1 + max((height(child.id) for child in children.get(node_id, [])), default=0)

    if level + (height(region_id) if region_id else 1) - 1 > 3:
        raise HTTPException(400, "最多支持省、市、区三级")
    if data.adcode:
        duplicate = db.query(Region.id).filter(Region.adcode == data.adcode, Region.id != (region_id or 0)).first()
        if duplicate:
            raise HTTPException(400, "行政区划代码已存在")
    for name, value in data.model_dump().items():
        setattr(region, name, value)
    region.level = level

    def sync_levels(parent_row):
        for child in children.get(parent_row.id, []):
            child.level = parent_row.level + 1
            sync_levels(child)

    if region_id:
        sync_levels(region)
    db.add(region)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "行政区划代码已存在")
    db.refresh(region)
    return region


def delete_region(db, region_id):
    region = require_region(db, region_id)
    if db.query(Region.id).filter(Region.parent_id == region_id).first():
        raise HTTPException(400, "请先删除下级区划")
    db.delete(region)
    db.commit()
    return {"message": "删除成功", "id": region_id}
