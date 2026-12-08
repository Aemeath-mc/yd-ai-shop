import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
from sqlalchemy import inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import SessionLocal, engine
from app.models.categories import Category
from app.models.goods import Goods
from app.models.regions import Region
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.user import AppUser
from app.models.banner import Banner
from app.utils.security import hash_password

BASE = Path(__file__).resolve().parents[1]
PHOTOS = [
    ("photo-1505740420928-5e560c06d30e", "耳机音响", "云东降噪头戴耳机", 299),
    ("photo-1523275335684-37898b6baf30", "智能手表", "云东运动智能手表", 399),
    ("photo-1521572163474-6864f9cf17ab", "纯棉T恤", "云东舒适纯棉T恤", 89),
    ("photo-1542291026-7eec264c27ff", "运动鞋", "云东轻量缓震跑鞋", 269),
    ("photo-1553062407-98eeb64c6a62", "双肩背包", "云东城市通勤双肩包", 159),
    ("photo-1511707171634-5f897ff02aa9", "手机配件", "云东数码随行套装", 129),
    ("photo-1519125323398-675f0ddb6308", "摄影器材", "云东便携摄影套装", 799),
    ("photo-1511385348-a52b4a160dc2", "咖啡茶饮", "云东精选咖啡礼盒", 99),
    ("photo-1495474472287-4d71bcdd2085", "咖啡器具", "云东手冲咖啡杯", 69),
    ("photo-1498837167922-ddd27525d352", "生鲜果蔬", "云东当季鲜果礼盒", 79),
]


def backup_business():
    backup = BASE / "data" / "backups" / datetime.now().strftime("%Y%m%d_%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    tables = ["order_item", "orders", "goods", "categories", "app_user", "banner"]
    with engine.connect() as connection:
        available = inspect(connection).get_table_names()
        for table in tables:
            if table in available:
                rows = [dict(row) for row in connection.execute(text(f'SELECT * FROM "{table}"')).mappings()]
                (backup / f"{table}.json").write_text(json.dumps(rows, ensure_ascii=False, default=str, indent=2), encoding="utf-8")
    print("业务数据备份：", backup)


def upload_photos():
    manifest = BASE / "data" / "seed_images.json"
    if manifest.exists():
        return json.loads(manifest.read_text(encoding="utf-8"))
    images = {}
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for photo_id, _, _, _ in PHOTOS:
            response = client.get(f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w=600&h=600&q=80")
            response.raise_for_status()
            response = client.post("http://127.0.0.1:8000/common/upload", files={"file": (photo_id + ".jpg", response.content, "image/jpeg")})
            response.raise_for_status()
            images[photo_id] = response.json()["url"]
            print("七牛云图片已上传", len(images), "/", len(PHOTOS), flush=True)
    manifest.write_text(json.dumps(images, ensure_ascii=False, indent=2), encoding="utf-8")
    return images


def seed_regions(db):
    if db.query(Region).count():
        return
    data = json.loads((BASE / "data" / "pca-code.json").read_text(encoding="utf-8"))
    data += [{"code": "71", "name": "台湾省"}, {"code": "81", "name": "香港特别行政区"}, {"code": "82", "name": "澳门特别行政区"}]

    def insert(nodes, parent=None, level=1):
        for sort, node in enumerate(nodes):
            region = Region(name=node["name"], adcode=node["code"].ljust(6, "0"), parent_id=parent, level=level, sort=sort, is_enabled=True)
            db.add(region)
            db.flush()
            if level < 3:
                insert(node.get("children", []), region.id, level + 1)

    insert(data)
    db.commit()


def seed_business(db, images, reset=False):
    if reset:
        backup_business()
        for model in [OrderItem, Order, Goods, Category, AppUser, Banner]:
            db.query(model).delete(synchronize_session=False)
        db.flush()
    elif db.query(Goods).count():
        print("已有商品数据，跳过业务样例；需要重置可显式使用 --reset-demo")
        return
    now = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)
    password = hash_password("123456")
    users = []
    for index in range(20):
        user = AppUser(username=f"yd_member_{index + 1:02}", password=password, nickname=["小云", "阿东", "林同学", "周小满", "晓雨"][index % 5] + str(index + 1),
                       avatar=images[PHOTOS[index % 10][0]], balance=Decimal("500.00") + index * 37, enabled=index != 19,
                       create_time=now - timedelta(days=20 - index))
        db.add(user)
        users.append(user)
    db.flush()
    goods_list = []
    for index, (photo_id, category_name, product_name, price) in enumerate(PHOTOS):
        parent = Category(name=["数码生活", "品质服饰", "户外出行", "居家好物", "美食生鲜"][index // 2] + ("精选" if index % 2 else ""), sort=index, is_enabled=True, image_url=images[photo_id])
        db.add(parent)
        db.flush()
        child = Category(name=category_name, parent_id=parent.id, image_url=images[photo_id], sort=0, is_enabled=True,
                         filter_attrs=[{"name": "款式", "values": ["标准款", "升级款"]}])
        db.add(child)
        db.flush()
        for variant in range(2):
            amount = price + variant * 30
            goods = Goods(name=product_name + (" Pro" if variant else ""), subtitle="云东严选 · 品质生活，安心选购", category_id=child.id,
                          cover_url=images[photo_id], gallery_urls=[images[photo_id]],
                          detail_html=f"# {product_name}\n\n云东严选，品质生活。\n\n## 商品亮点\n- 精选材质，舒适体验\n- 支持七天无理由退货\n- 标准款与升级款可选\n\n![商品实拍]({images[photo_id]})\n\n| 项目 | 说明 |\n| --- | --- |\n| 品牌 | 云东严选 |\n| 售后 | 全国联保 |",
                          specs=[{"name": "款式", "values": ["标准款", "升级款"]}],
                          skus=[{"spec": "款式:标准款", "price": amount, "original_price": amount + 100, "stock": 68 + index},
                                {"spec": "款式:升级款", "price": amount + 50, "original_price": amount + 150, "stock": 38 + index}],
                          min_price=amount, sales=37 + index * 19, is_on_shelf=index != 8)
            db.add(goods)
            goods_list.append(goods)
    db.flush()
    for index in range(20):
        goods = goods_list[index]
        created = now - timedelta(days=index % 7, hours=index % 3)
        status = [1, 2, 3, 0, 4, 6, 1][index % 7]
        order = Order(order_no=f"YD{now:%Y%m%d}{index + 1:08}", user_id=users[index].id, total_amount=goods.min_price, pay_amount=goods.min_price,
                      freight=0, status=status, pay_type="balance" if status not in (0, 4) else None,
                      receiver_name=users[index].nickname, receiver_province="湖北省", receiver_city="武汉市", receiver_district="洪山区",
                      receiver_address=f"云东示范路{index + 1}号（教学测试地址）", remark="课程演示订单", create_time=created,
                      pay_time=created if status not in (0, 4) else None)
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, goods_id=goods.id, product_name=goods.name, product_cover=goods.cover_url,
                         spec="款式:标准款", price=goods.min_price, quantity=1, subtotal=goods.min_price))
    for index in range(15):
        db.add(Banner(title=f"云东好物推荐 {index + 1}", image_url=images[PHOTOS[index % 10][0]],
                      link_url=f"/goods/{goods_list[index].id}", sort=index, is_enabled=index < 5))
    db.commit()
    print("样例完成：用户20、分类20、商品20、订单20、明细20、轮播15")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-demo", action="store_true")
    args = parser.parse_args()
    images = upload_photos()
    with SessionLocal() as db:
        seed_regions(db)
        seed_business(db, images, reset=args.reset_demo)
        print("真实区划条数：", db.query(Region).count())
