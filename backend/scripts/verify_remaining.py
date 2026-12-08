import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.postgres import SessionLocal
from app.models.order import Order
from app.models.user import AppUser

records = []
checks = []
client = httpx.Client(base_url="http://127.0.0.1:8000", timeout=30)


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    checks.append(label)


def request(method, path, payload=None, expected=200, title=None, source=None):
    response = client.request(method, path, json=payload) if payload is not None else client.request(method, path)
    check(response.status_code == expected, f"{method} {path} -> {expected}; actual={response.status_code}")
    body = response.json()
    if title:
        source_path = ROOT / "backend" / "app" / "router" / "admin" / source
        records.append({"title": title, "method": method, "url": str(response.request.url),
                        "request": payload, "status": response.status_code, "response": body,
                        "time": datetime.now().astimezone().isoformat(),
                        "source_path": "backend/app/router/admin/" + source,
                        "source": source_path.read_text(encoding="utf-8")})
    return body


def main():
    for path in ["categories", "goods", "orders", "regions", "dashboard"]:
        request("GET", "/admin/" + path, expected=401)
    login = request("POST", "/admins/login", {"username": "admin", "password": "admin123"})
    client.headers["Authorization"] = "Bearer " + login["token"]
    parent = request("POST", "/admin/categories", {"name": "接口验收一级", "sort": 99}, 201, "分类增加", "categories.py")
    parent_id = parent["id"]
    child = request("POST", "/admin/categories", {"name": "接口验收二级", "parent_id": parent_id,
        "filter_attrs": [{"name": "颜色", "values": "白,黑"}]}, 201)
    child_id = child["id"]
    request("GET", "/admin/categories", title="分类查询", source="categories.py")
    request("POST", f"/admin/categories/{parent_id}/delete", expected=400)
    request("POST", "/admin/categories", {"name": "不允许三级", "parent_id": child_id}, expected=400)
    request("POST", f"/admin/categories/{parent_id}/update", {"name": "循环", "parent_id": parent_id}, expected=400)
    request("POST", f"/admin/categories/{child_id}/update", {"name": "接口验收二级已修改", "parent_id": parent_id,
            "filter_attrs": [{"name": "颜色", "values": ["白", "黑"]}]}, title="分类修改", source="categories.py")
    payload = {"name": "接口验收无线鼠标", "category_id": child_id,
               "specs": [{"name": "颜色", "values": ["白", "黑"]}],
               "skus": [{"spec": "颜色:白", "price": "99.00", "stock": 20}, {"spec": "颜色:黑", "price": "109.00", "stock": 30}]}
    request("POST", "/admin/goods", {**payload, "category_id": parent_id}, expected=400)
    request("POST", "/admin/goods", {**payload, "skus": payload["skus"][:1]}, expected=400)
    goods = request("POST", "/admin/goods", payload, 201, "商品增加", "goods.py")
    goods_id = goods["id"]
    check(Decimal(goods["min_price"]) == Decimal("99"), "SKU最低价计算正确")
    result = request("GET", f"/admin/goods?category_id={parent_id}&keyword=接口验收", title="商品查询", source="goods.py")
    check(result["total"] == 1, "一级分类筛选覆盖子类商品")
    request("POST", f"/admin/categories/{child_id}/delete", expected=400)
    request("POST", f"/admin/goods/{goods_id}/update", {"is_on_shelf": False}, title="商品修改", source="goods.py")
    request("POST", f"/admin/goods/{goods_id}/update", {"name": None}, expected=422)
    request("POST", f"/admin/goods/{goods_id}/delete", title="商品删除", source="goods.py")
    request("POST", f"/admin/categories/{child_id}/delete", title="分类删除", source="categories.py")
    request("POST", f"/admin/categories/{parent_id}/delete")
    request("GET", "/admin/goods?page=0", expected=422)
    request("GET", "/admin/goods?limit=101", expected=422)
    request("GET", "/admin/goods?keyword=%25")
    image = next(iter(json.loads((ROOT / "backend/data/seed_images.json").read_text(encoding="utf-8")).values()))
    banner = request("POST", "/admin/banners", {"image_url": image, "link_url": "/goods", "sort": 99}, 201, "banners增加", "banners.py")
    banner_id = banner["id"]
    request("GET", "/admin/banners?page=1&limit=5", title="banners查询", source="banners.py")
    request("POST", f"/admin/banners/{banner_id}/update", {"image_url": image, "sort": 98, "is_enabled": False}, title="banners修改", source="banners.py")
    request("POST", f"/admin/banners/{banner_id}/delete", title="banners删除", source="banners.py")
    province = request("POST", "/admin/regions", {"name": "接口验收省", "adcode": "test900001"}, 201, "省市区增加", "regions.py")
    province_id = province["id"]
    city = request("POST", "/admin/regions", {"name": "接口验收市", "parent_id": province_id, "adcode": "test900002"}, 201)
    district = request("POST", "/admin/regions", {"name": "接口验收区", "parent_id": city["id"], "adcode": "test900003"}, 201)
    region_tree = request("GET", "/admin/regions?keyword=海淀", title="省市区查询", source="regions.py")
    check(region_tree["items"][0]["name"] == "北京市", "区县关键词保留省市祖先")
    request("POST", "/admin/regions", {"name": "第四级", "parent_id": district["id"]}, expected=400)
    request("POST", f"/admin/regions/{province_id}/update", {"name": "环", "parent_id": district["id"]}, expected=400)
    request("POST", f"/admin/regions/{province_id}/delete", expected=400)
    request("POST", f"/admin/regions/{district['id']}/update", {"name": "接口验收区已修改", "parent_id": city["id"], "adcode": "test900003"}, title="省市区修改", source="regions.py")
    request("POST", f"/admin/regions/{district['id']}/delete", title="省市区删除", source="regions.py")
    request("POST", f"/admin/regions/{city['id']}/delete")
    request("POST", f"/admin/regions/{province_id}/delete")
    orders = request("GET", "/admin/orders?limit=5", title="订单列表", source="orders.py")
    first = orders["items"][0]
    detail = request("GET", f"/admin/orders/{first['id']}", title="订单详情", source="orders.py")
    check(bool(detail["items"]) and bool(detail["address"]), "订单详情包含商品和地址快照")
    pending = request("GET", "/admin/orders?status=pending_ship")["items"][0]
    order_id = pending["id"]
    with SessionLocal() as db:
        user_id = db.get(Order, order_id).user_id
        before_balance = db.get(AppUser, user_id).balance
    shipped = request("POST", f"/admin/orders/{order_id}/ship", title="订单发货", source="orders.py")
    check(shipped["status"] == "pending_receive", "发货状态正确")
    request("POST", f"/admin/orders/{order_id}/ship", expected=400)
    refunded = request("POST", f"/admin/orders/{order_id}/return", title="订单退款", source="orders.py")
    request("POST", f"/admin/orders/{order_id}/return", expected=400)
    with SessionLocal() as db:
        check(db.get(AppUser, user_id).balance == before_balance + Decimal(refunded["amount"]), "重复退款被拒绝且余额仅返还一次")
    dashboard = request("GET", "/admin/dashboard", title="看板统计", source="dashboard.py")
    check(len(dashboard["sales_last_7_days"]) == 7, "近七日补零完整")
    with SessionLocal() as db:
        valid = db.query(Order).filter(Order.status.in_((1, 2, 3))).all()
        check(Decimal(dashboard["total_gmv"]) == sum((order.pay_amount for order in valid), Decimal(0)), "GMV与数据库有效订单一致")
        check(dashboard["total_orders"] == len(valid), "累计订单统计正确")
    (ROOT / "submission/evidence.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "submission/验证结果.json").write_text(json.dumps({"passed": len(checks), "checks": checks, "screenshots": len(records)}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"验证通过 {len(checks)} 项；生成 {len(records)} 份真实请求响应记录")


if __name__ == "__main__":
    main()
