# -*- coding: utf-8 -*-
"""
云东运营后台 —— 数据库初始化脚本（幂等，可重复执行）

依据 UI 设计稿：
  - 登录页：运营后台账号登录（账号 / 密码）
  - 侧边栏：看板 / 分类 / 商品 / 订单 / 轮播 / 用户 / 省市区
  - 用户管理：登录账号、密码、昵称、手机号、头像 URL、启用、余额

执行：
    python scripts/init_schema.py
"""
import os
import sys
import json
from pathlib import Path

import bcrypt
import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.utils.config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


# ---------------------------------------------------------------- DDL
DDL = """
-- ========== 1. 后台管理员（登录页） ==========
CREATE TABLE IF NOT EXISTS admin (
    id              serial          PRIMARY KEY,
    username        varchar(50)     NOT NULL UNIQUE,
    password        varchar(255)    NOT NULL,
    nickname        varchar(50),
    avatar          varchar(255),
    enabled         boolean         NOT NULL DEFAULT true,
    last_login_time timestamp,
    create_time     timestamp       NOT NULL DEFAULT now(),
    update_time     timestamp       NOT NULL DEFAULT now()
);
COMMENT ON TABLE admin IS '后台管理员账号（登录页）';
COMMENT ON COLUMN admin.username IS '登录账号';
COMMENT ON COLUMN admin.password IS '密码（bcrypt 哈希）';
COMMENT ON COLUMN admin.enabled IS '是否启用';

-- ========== 2. 前台用户（用户管理） ==========
CREATE TABLE IF NOT EXISTS app_user (
    id              serial          PRIMARY KEY,
    username        varchar(50)     NOT NULL UNIQUE,
    password        varchar(255)    NOT NULL,
    nickname        varchar(50),
    phone           varchar(20),
    avatar          varchar(255),
    balance         numeric(12,2)   NOT NULL DEFAULT 0,
    enabled         boolean         NOT NULL DEFAULT true,
    last_login_time timestamp,
    create_time     timestamp       NOT NULL DEFAULT now(),
    update_time     timestamp       NOT NULL DEFAULT now()
);
COMMENT ON TABLE app_user IS '前台用户';
COMMENT ON COLUMN app_user.username IS '登录账号';
COMMENT ON COLUMN app_user.password IS '密码（bcrypt 哈希）';
COMMENT ON COLUMN app_user.nickname IS '昵称（前台展示用）';
COMMENT ON COLUMN app_user.phone IS '手机号';
COMMENT ON COLUMN app_user.avatar IS '头像 URL';
COMMENT ON COLUMN app_user.balance IS '账户余额';
COMMENT ON COLUMN app_user.enabled IS '是否启用';

-- ========== 3. 分类 ==========
CREATE TABLE IF NOT EXISTS category (
    id          serial      PRIMARY KEY,
    parent_id   integer     NOT NULL DEFAULT 0,
    name        varchar(50) NOT NULL,
    icon        varchar(255),
    sort        integer     NOT NULL DEFAULT 0,
    enabled     boolean     NOT NULL DEFAULT true,
    create_time timestamp   NOT NULL DEFAULT now(),
    update_time timestamp   NOT NULL DEFAULT now()
);
COMMENT ON TABLE category IS '商品分类';
COMMENT ON COLUMN category.parent_id IS '父分类 ID，0 表示顶级';
COMMENT ON COLUMN category.sort IS '排序值，越小越靠前';

-- ========== 4. 商品 ==========
CREATE TABLE IF NOT EXISTS product (
    id             serial        PRIMARY KEY,
    category_id    integer       REFERENCES category(id) ON DELETE SET NULL,
    name           varchar(100)  NOT NULL,
    subtitle       varchar(200),
    cover          varchar(255),
    images         text,
    price          numeric(10,2) NOT NULL DEFAULT 0,
    original_price numeric(10,2),
    stock          integer       NOT NULL DEFAULT 0,
    sales          integer       NOT NULL DEFAULT 0,
    detail         text,
    sort           integer       NOT NULL DEFAULT 0,
    status         smallint      NOT NULL DEFAULT 1,
    create_time    timestamp     NOT NULL DEFAULT now(),
    update_time    timestamp     NOT NULL DEFAULT now()
);
COMMENT ON TABLE product IS '商品';
COMMENT ON COLUMN product.cover IS '主图 URL';
COMMENT ON COLUMN product.images IS '图集，JSON 数组字符串';
COMMENT ON COLUMN product.price IS '售价';
COMMENT ON COLUMN product.original_price IS '划线价';
COMMENT ON COLUMN product.stock IS '库存';
COMMENT ON COLUMN product.sales IS '销量';
COMMENT ON COLUMN product.status IS '状态：1 上架，0 下架';

-- ========== 5. 订单 ==========
CREATE TABLE IF NOT EXISTS orders (
    id               serial        PRIMARY KEY,
    order_no         varchar(32)   NOT NULL UNIQUE,
    user_id          integer       REFERENCES app_user(id) ON DELETE SET NULL,
    total_amount     numeric(12,2) NOT NULL DEFAULT 0,
    pay_amount       numeric(12,2) NOT NULL DEFAULT 0,
    freight          numeric(10,2) NOT NULL DEFAULT 0,
    status           smallint      NOT NULL DEFAULT 0,
    pay_type         varchar(20),
    receiver_name    varchar(50),
    receiver_phone   varchar(20),
    receiver_province varchar(50),
    receiver_city    varchar(50),
    receiver_district varchar(50),
    receiver_address varchar(255),
    remark           varchar(255),
    pay_time         timestamp,
    ship_time        timestamp,
    finish_time      timestamp,
    create_time      timestamp     NOT NULL DEFAULT now(),
    update_time      timestamp     NOT NULL DEFAULT now()
);
COMMENT ON TABLE orders IS '订单';
COMMENT ON COLUMN orders.order_no IS '订单号';
COMMENT ON COLUMN orders.total_amount IS '商品总额';
COMMENT ON COLUMN orders.pay_amount IS '实付金额';
COMMENT ON COLUMN orders.status IS '状态：0 待付款 1 待发货 2 待收货 3 已完成 4 已取消 5 退款中 6 已退款';
COMMENT ON COLUMN orders.pay_type IS '支付方式：wechat / alipay / balance';

-- ========== 6. 订单明细 ==========
CREATE TABLE IF NOT EXISTS order_item (
    id            serial        PRIMARY KEY,
    order_id      integer       NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id    integer       REFERENCES product(id) ON DELETE SET NULL,
    product_name  varchar(100)  NOT NULL,
    product_cover varchar(255),
    price         numeric(10,2) NOT NULL DEFAULT 0,
    quantity      integer       NOT NULL DEFAULT 1,
    subtotal      numeric(12,2) NOT NULL DEFAULT 0,
    create_time   timestamp     NOT NULL DEFAULT now()
);
COMMENT ON TABLE order_item IS '订单明细（下单时快照商品名称/图片/价格）';

-- ========== 7. 轮播 ==========
CREATE TABLE IF NOT EXISTS banner (
    id          serial       PRIMARY KEY,
    title       varchar(100),
    image_url   varchar(255) NOT NULL,
    link_url    varchar(255),
    position    varchar(20)  NOT NULL DEFAULT 'home',
    sort        integer      NOT NULL DEFAULT 0,
    enabled     boolean      NOT NULL DEFAULT true,
    create_time timestamp    NOT NULL DEFAULT now(),
    update_time timestamp    NOT NULL DEFAULT now()
);
COMMENT ON TABLE banner IS '轮播图';
COMMENT ON COLUMN banner.position IS '展示位置，默认 home 首页';

-- ========== 8. 省市区 ==========
CREATE TABLE IF NOT EXISTS region (
    id          serial      PRIMARY KEY,
    code        varchar(12) NOT NULL UNIQUE,
    name        varchar(50) NOT NULL,
    level       smallint    NOT NULL,
    parent_code varchar(12) NOT NULL DEFAULT '0',
    sort        integer     NOT NULL DEFAULT 0,
    create_time timestamp   NOT NULL DEFAULT now()
);
COMMENT ON TABLE region IS '省市区行政区划';
COMMENT ON COLUMN region.code IS '行政区划代码';
COMMENT ON COLUMN region.level IS '层级：1 省 2 市 3 区县';
COMMENT ON COLUMN region.parent_code IS '父级区划代码，顶级为 0';

-- ========== 索引 ==========
-- 手机号唯一（允许多个未填）：既防重复，也能加速按手机号查询
CREATE UNIQUE INDEX IF NOT EXISTS uq_app_user_phone  ON app_user (phone) WHERE phone IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_app_user_enabled      ON app_user (enabled);
CREATE INDEX IF NOT EXISTS idx_category_parent       ON category (parent_id);
CREATE INDEX IF NOT EXISTS idx_product_category      ON product (category_id);
CREATE INDEX IF NOT EXISTS idx_product_status        ON product (status);
CREATE INDEX IF NOT EXISTS idx_orders_user           ON orders (user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status         ON orders (status);
CREATE INDEX IF NOT EXISTS idx_orders_create_time    ON orders (create_time);
CREATE INDEX IF NOT EXISTS idx_order_item_order      ON order_item (order_id);
CREATE INDEX IF NOT EXISTS idx_banner_position       ON banner (position);
CREATE INDEX IF NOT EXISTS idx_region_parent         ON region (parent_code);
CREATE INDEX IF NOT EXISTS idx_region_level          ON region (level);
"""


def main() -> int:
    conn = psycopg2.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD, dbname=DB_NAME
    )
    conn.set_session(autocommit=False)
    cur = conn.cursor()

    cur.execute(DDL)

    # ---------------- 初始数据：后台管理员（登录页 admin / admin123）
    cur.execute(
        """
        INSERT INTO admin (username, password, nickname, enabled)
        VALUES (%s, %s, %s, true)
        ON CONFLICT (username) DO NOTHING;
        """,
        ("admin", hash_password("admin123"), "超级管理员"),
    )

    # ---------------- 初始数据：设计稿中的 demo 用户
    cur.execute(
        """
        INSERT INTO app_user (id, username, password, nickname, phone, avatar, balance, enabled)
        VALUES (2, %s, %s, %s, %s, %s, %s, true)
        ON CONFLICT (id) DO NOTHING;
        """,
        (
            "demo",
            hash_password("123456"),
            "小云东",
            "18888888888",
            "/avatars/demo.jpg",
            731.10,
        ),
    )
    # 显式写入 id=2 后校正序列，避免后续自增主键冲突
    cur.execute(
        "SELECT setval(pg_get_serial_sequence('app_user','id'), "
        "(SELECT COALESCE(MAX(id), 1) FROM app_user));"
    )

    conn.commit()

    # ---------------- 验证：回读表清单与字段
    cur.execute(
        """
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'public' ORDER BY table_name;
        """
    )
    tables = [r[0] for r in cur.fetchall()]

    columns = {}
    for t in tables:
        cur.execute(
            """
            SELECT column_name, data_type, character_maximum_length, numeric_precision, numeric_scale, is_nullable
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position;
            """,
            (t,),
        )
        columns[t] = [
            {
                "name": c[0],
                "type": c[1],
                "len": c[2],
                "precision": c[3],
                "scale": c[4],
                "nullable": c[5],
            }
            for c in cur.fetchall()
        ]

    cur.execute("SELECT id, username, nickname, phone, balance, enabled FROM app_user ORDER BY id;")
    users = cur.fetchall()
    cur.execute("SELECT id, username, nickname, enabled FROM admin ORDER BY id;")
    admins = cur.fetchall()

    cur.close()
    conn.close()

    report = {
        "database": DB_NAME,
        "tables": tables,
        "columns": columns,
        "admins": [
            {"id": a[0], "username": a[1], "nickname": a[2], "enabled": a[3]} for a in admins
        ],
        "app_users": [
            {
                "id": u[0],
                "username": u[1],
                "nickname": u[2],
                "phone": u[3],
                "balance": str(u[4]),
                "enabled": u[5],
            }
            for u in users
        ],
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_schema_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("schema ready:", ", ".join(tables))
    return 0


if __name__ == "__main__":
    sys.exit(main())
