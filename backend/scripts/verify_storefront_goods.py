import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import engine, get_db
from app.models.categories import Category
from app.models.goods import Goods
from app.router.goods import router
from app.service.storefront_goods_service import list_goods
from decimal import Decimal


def main():
    prefix = "storefront_" + uuid4().hex[:16]
    base_id = 1000000000 + int(uuid4().hex[:7], 16)
    now = datetime.now(timezone.utc)
    attributes = [
        {"name": "颜色", "values": ["黑色", "白色", "黑色加长"]},
        {"name": "尺码", "values": ["M", "L"]},
    ]
    checks = []
    with engine.connect() as connection:
        transaction = connection.begin()
        db = Session(bind=connection)
        try:
            db.add_all([
                Category(id=base_id, name=prefix, is_enabled=True),
                Category(id=base_id + 1, name=prefix + " disabled", is_enabled=False),
            ])
            db.flush()
            db.add_all([
                Category(id=base_id + 2, name=prefix, parent_id=base_id, is_enabled=True, filter_attrs=attributes),
                Category(id=base_id + 3, name=prefix, parent_id=base_id, is_enabled=True),
                Category(id=base_id + 4, name=prefix, parent_id=base_id, is_enabled=False),
                Category(id=base_id + 5, name=prefix, parent_id=base_id + 1, is_enabled=True),
            ])
            db.flush()

            def add_goods(offset, suffix, category_offset, sales, days_ago, specs, on_shelf=True):
                db.add(Goods(
                    id=base_id + 100 + offset, name=prefix + suffix,
                    category_id=base_id + category_offset, sales=sales,
                    min_price="99.90", is_on_shelf=on_shelf,
                    created_at=now - timedelta(days=days_ago),
                    skus=[{"spec": spec, "price": "99.90", "stock": 10} for spec in specs],
                ))

            add_goods(0, " literal%_ Alpha", 2, 30, 0, ["颜色:黑色 / 尺码:M"])
            add_goods(1, " literalAB Beta", 2, 90, 2, ["颜色:黑色 / 尺码:L", "颜色:白色 / 尺码:M"])
            add_goods(2, " Gamma", 2, 90, 1, ["颜色:黑色加长 / 尺码:M"])
            add_goods(3, " Delta", 3, 5, 3, [""])
            add_goods(4, " off shelf", 2, 999, 0, ["颜色:黑色 / 尺码:M"], False)
            add_goods(5, " disabled child", 4, 999, 0, [""])
            add_goods(6, " disabled parent", 5, 999, 0, [""])
            db.flush()

            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[get_db] = lambda: db

            def check(condition, label):
                assert condition, label
                checks.append(label)

            with TestClient(app) as client:
                def request(params=None, status=200):
                    response = client.get("/goods", params={"keyword": prefix, **(params or {})})
                    check(response.status_code == status, f"status {status}: {params}")
                    return response.json()

                def ids(body):
                    return [item["id"] - base_id - 100 for item in body["items"]]

                body = request()
                check(body["total"] == 4 and ids(body) == [3, 2, 1, 0], "public visibility and comprehensive ordering")
                check(body["filter_attrs"] == [], "global list has no dynamic attributes")
                check(ids(request({"sort": "sales"})) == [2, 1, 0, 3], "historical sales and stable tie ordering")
                check(ids(request({"sort": "newest"})) == [0, 2, 1, 3], "publication time ordering")
                body = request({"page": 2, "limit": 2})
                check(body["total"] == 4 and ids(body) == [1, 0], "filter total before pagination")
                check(request({"page": 99})["items"] == [], "page beyond last")
                check(request({"category_id": base_id})["total"] == 4, "parent category includes enabled children")
                body = request({"category_id": base_id + 2})
                check(body["total"] == 3 and body["filter_attrs"] == attributes, "child category and dynamic attributes")
                body = request({"keyword": prefix + " literal%_"})
                check(ids(body) == [0], "keyword percent and underscore treated literally")
                check(request({"keyword": prefix + " no match"})["total"] == 0, "unmatched keyword")
                body = request({"category_id": base_id + 2, "filters": json.dumps({"颜色": "黑色", "尺码": "M"})})
                check(ids(body) == [0] and body["total"] == 1, "all filters must match the same SKU with exact values")
                check(body["filter_attrs"] == attributes, "selected filters preserve all category options")
                body = request({"category_id": base_id + 2, "filters": json.dumps({"颜色": "黑色"})})
                check(ids(body) == [1, 0], "partial SKU filtering and no duplicated products")
                body = request({"category_id": base_id + 2, "filters": json.dumps({"颜色": "白色", "尺码": "L"})})
                check(body["total"] == 0, "missing SKU combination")
                check(request({"filters": "{}"})["total"] == 4, "clear dynamic filters")
                request({"category_id": base_id + 1}, 404)
                request({"category_id": base_id + 4}, 404)
                request({"category_id": base_id + 5}, 404)
                for selected_category in (None, base_id):
                    params = {"filters": json.dumps({"颜色": "黑色"})}
                    if selected_category is not None:
                        params["category_id"] = selected_category
                    request(params, 400)
                request({"category_id": base_id + 2, "filters": json.dumps({"unknown": "x"})}, 400)
                request({"category_id": base_id + 2, "filters": json.dumps({"颜色": "红色"})}, 400)
                for params in (
                    {"page": 0}, {"limit": 0}, {"limit": 101}, {"category_id": 0},
                    {"sort": "invalid"}, {"filters": "bad"}, {"filters": "[]"},
                    {"filters": "null"}, {"filters": '{"颜色":123}'},
                    {"filters": '{"颜色":["黑色"]}'},
                ):
                    request(params, 422)
                operation = app.openapi()["paths"]["/goods"]["get"]
                check("security" not in operation, "no admin login dependency")
                request({"min_price": -1}, 422)
                request({"min_price": 200, "max_price": 100}, 422)
                request({"max_price": "NaN"}, 422)
                check(request({"max_price": "99.89"})["total"] == 0, "actual SKU price budget filtering")
                goods = db.get(Goods, base_id + 100)
                goods.skus = [{"spec": "颜色:黑色 / 尺码:M", "price": "200", "stock": 10},
                              {"spec": "颜色:白色 / 尺码:M", "price": "50", "stock": 10}]
                db.flush()
                result = list_goods(db, 1, 100, prefix, filters={"颜色": "黑色", "尺码": "M"},
                                    max_price=Decimal("100"), in_stock=True, guide_filters=True)
                check(all(item["id"] != goods.id for item in result["items"]), "color and budget cannot match different SKUs")
                result = list_goods(db, 1, 100, prefix, filters={"颜色": "黑色", "尺码": "M"},
                                    max_price=Decimal("300"), in_stock=True, guide_filters=True)
                selected = next(item for item in result["items"] if item["id"] == goods.id)
                check(selected["min_price"] == Decimal("200"), "display matching SKU minimum instead of other color minimum")
                goods.skus = [{"spec": "颜色:黑色 / 尺码:M", "price": "20", "stock": 0},
                              {"spec": "颜色:白色 / 尺码:M", "price": "bad", "stock": 10},
                              {"spec": "颜色:白色 / 尺码:M", "price": "20", "stock": "invalid"}]
                db.flush()
                result = list_goods(db, 1, 100, prefix, max_price=Decimal("100"), in_stock=True, guide_filters=True)
                check(all(item["id"] != goods.id for item in result["items"]), "invalid price, stock and sold-out SKUs excluded without cast errors")
        finally:
            db.close()
            if transaction.is_active:
                transaction.rollback()
    print(f"PASS: {len(checks)} checks; database fixtures rolled back")


if __name__ == "__main__":
    main()
