"""小规模本机演示：catalog 初始化目录；orders 通过已启动的本机 API 下单。"""
import argparse
import os
import sys
from pathlib import Path

import httpx
from sqlalchemy import text

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.db.postgres import SessionLocal, engine
from app.models.admin import Admin
from app.models.categories import Category
from app.models.goods import Goods
from app.models.regions import Region
from app.models.user import AppUser
from app.utils.security import hash_password
from init_schema import DDL
from seed_remaining import seed_regions

ADMIN = 'local_admin'
SPEC = '款式:标准款'
PRODUCTS = (
    ('白瓷咖啡杯', 39, 'cup.svg'),
    ('方格笔记本', 18, 'notebook.svg'),
    ('帆布手提袋', 59, 'tote.svg'),
)
USERS = (('demo01', '小林', 1, 'alipay'), ('demo02', '小周', 2, 'balance'), ('demo03', '小陈', 1, 'balance'))


def require_local():
    if engine.url.host != '127.0.0.1' or engine.url.database != 'yd_ai_shop_local':
        raise SystemExit('只允许操作 127.0.0.1 上的 yd_ai_shop_local。')
    with engine.connect() as connection:
        if connection.scalar(text('SELECT current_database()')) != 'yd_ai_shop_local':
            raise SystemExit('数据库名不匹配。')
    if not all(os.getenv(key) for key in ('LOCAL_DEMO_USER_PASSWORD', 'LOCAL_DEMO_ADMIN_PASSWORD')):
        raise SystemExit('请先设置本地演示账号密码。')


def catalog():
    with engine.begin() as connection:
        connection.exec_driver_sql(DDL)
        connection.exec_driver_sql((BACKEND / 'scripts/remaining_schema.sql').read_text(encoding='utf-8'))
    with SessionLocal() as db:
        seed_regions(db)
        if not db.query(Admin).filter_by(username=ADMIN).first():
            db.add(Admin(username=ADMIN, nickname='本机运营', password=hash_password(os.environ['LOCAL_DEMO_ADMIN_PASSWORD'])))
        parent = db.query(Category).filter_by(name='生活好物', parent_id=None).first()
        if not parent:
            parent = Category(name='生活好物', sort=0, is_enabled=True)
            db.add(parent); db.flush()
        child = db.query(Category).filter_by(name='日用精选', parent_id=parent.id).first()
        specs = [{'name': '款式', 'values': ['标准款']}]
        if not child:
            child = Category(name='日用精选', parent_id=parent.id, filter_attrs=specs, is_enabled=True)
            db.add(child); db.flush()
        for name, price, filename in PRODUCTS:
            if db.query(Goods).filter_by(category_id=child.id, name=name).first():
                continue
            image = f'/api/demo-assets/{filename}'
            db.add(Goods(name=name, subtitle='云东生活好物 · 本地演示', category_id=child.id,
                         cover_url=image, gallery_urls=[image], detail_html=f'## {name}\n\n本地商城演示商品。',
                         specs=specs, skus=[{'spec': SPEC, 'price': price, 'stock': 20}],
                         min_price=price, sales=0, is_on_shelf=True))
        db.commit()
        print('Local catalog ready:', db.query(Goods).count(), 'products;', db.query(Region).count(), 'regions.')


def orders():
    with SessionLocal() as db, httpx.Client(base_url='http://127.0.0.1:8000', trust_env=False, timeout=15) as client:
        def api(method, path, token=None, data=None):
            headers = {'Authorization': 'Bearer ' + token} if token else {}
            response = client.request(method, path, headers=headers, json=data)
            response.raise_for_status()
            return response.json()

        admin = api('POST', '/admins/login', data={'username': ADMIN, 'password': os.environ['LOCAL_DEMO_ADMIN_PASSWORD']})
        if admin['admin']['id'] != db.query(Admin).filter_by(username=ADMIN).one().id:
            raise SystemExit('API 与本机数据库的管理员不匹配。')
        region_ids = [db.query(Region).filter_by(adcode=code).one().id for code in ('310000', '310100', '310101')]
        for index, (username, nickname, quantity, method) in enumerate(USERS):
            login = {'username': username, 'password': os.environ['LOCAL_DEMO_USER_PASSWORD']}
            if not db.query(AppUser).filter_by(username=username).first():
                api('POST', '/users/register', data={**login, 'nickname': nickname})
            token = api('POST', '/users/login', data=login)['token']
            if api('GET', '/orders', token)['items']:
                print(username, 'already has an order; skipped.'); continue
            addresses = api('GET', '/addresses', token)
            address = addresses[0] if addresses else api('POST', '/addresses', token, {
                'receiver_name': nickname, 'phone': f'1990000000{index}', 'province_id': region_ids[0],
                'city_id': region_ids[1], 'district_id': region_ids[2], 'detail': f'演示地址 {index + 1} 号（不发货）', 'is_default': True})
            if method == 'balance' and not api('GET', '/wallet/logs', token):
                api('POST', '/wallet/recharge', token, {'amount': 200})
            product = db.query(Goods).join(Category).filter(Goods.name == PRODUCTS[index][0], Category.name == '日用精选').one()
            cart = next((item for item in api('GET', '/cart', token)['items'] if item['goods_id'] == product.id and item['spec'] == SPEC), None)
            if not cart:
                cart = api('POST', '/cart', token, {'goods_id': product.id, 'spec': SPEC, 'quantity': quantity})
            elif cart['quantity'] != quantity:
                raise SystemExit(f'{username} 已有不同数量的购物车记录，未继续。')
            order = api('POST', '/orders', token, {'address_id': address['id'], 'cart_ids': [cart['id']], 'payment_method': method})
            if username == 'demo03':
                api('POST', f"/admin/orders/{order['id']}/ship", admin['token'])
            result = api('GET', f"/orders/{order['id']}", token)
            print(username, result['order_no'], result['status'], result['amount'])
    run = BACKEND.parent / '.local-run'
    run.mkdir(exist_ok=True)
    (run / '演示账号.txt').write_text(
        '以下仅为本机测试账号，不用于生产。\n\n商城：http://127.0.0.1:5174/login\n账号：'
        + ' / '.join(user[0] for user in USERS) + '\n共同密码：' + os.environ['LOCAL_DEMO_USER_PASSWORD']
        + '\n\n运营后台：http://127.0.0.1:5173/login\n账号：' + ADMIN + '\n密码：'
        + os.environ['LOCAL_DEMO_ADMIN_PASSWORD'] + '\n', encoding='utf-8-sig')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('catalog', 'orders'))
    args = parser.parse_args()
    require_local()
    (catalog if args.phase == 'catalog' else orders)()
