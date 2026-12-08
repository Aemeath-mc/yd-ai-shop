from decimal import Decimal

from app.models.cart import Cart
from app.models.goods import Goods
from app.models.user import AppUser


class CartService:
    def __init__(self, db):
        self.db = db

    def list(self, user_id):
        rows = self.db.query(Cart).filter(Cart.user_id == user_id).order_by(Cart.id.desc()).all()
        goods_map = {item.id: item for item in self.db.query(Goods).filter(Goods.id.in_([row.goods_id for row in rows])).all()} if rows else {}
        items, count, amount = [], 0, Decimal("0")
        for row in rows:
            goods = goods_map.get(row.goods_id)
            sku = self.find_sku(goods, row.spec) if goods else None
            if not goods or not sku:
                continue
            item = self.to_item(row, goods, sku)
            items.append(item)
            count += row.quantity
            amount += item["price"] * row.quantity
        return {"items": items, "count": count, "amount": amount}

    def add(self, user_id, data, *, commit=True):
        self.db.query(AppUser).filter(AppUser.id == user_id).with_for_update().first()
        goods = self.db.query(Goods).filter(Goods.id == data.goods_id).populate_existing().with_for_update().first()
        if not goods or not goods.is_on_shelf:
            raise ValueError("商品不存在或已下架")
        sku = self.find_sku(goods, data.spec)
        if not sku:
            raise ValueError("请选择完整规格")
        spec = self.normalize(sku.get("spec", ""))
        stock = int(sku.get("stock") or 0)
        row = self.db.query(Cart).filter(Cart.user_id == user_id, Cart.goods_id == goods.id, Cart.spec == spec).first()
        quantity = (row.quantity if row else 0) + data.quantity
        if quantity > stock:
            raise ValueError("库存不足")
        if row:
            row.quantity = quantity
        else:
            row = Cart(user_id=user_id, goods_id=goods.id, spec=spec, quantity=quantity)
            self.db.add(row)
        self.db.flush()
        if commit:
            self.db.commit(); self.db.refresh(row)
        return self.to_item(row, goods, sku)

    def update(self, user_id, cart_id, data):
        row = self.own(user_id, cart_id)
        goods = self.db.get(Goods, row.goods_id)
        sku = self.find_sku(goods, row.spec) if goods else None
        if not sku:
            raise ValueError("商品或规格不存在")
        if data.quantity > int(sku.get("stock") or 0):
            raise ValueError("库存不足")
        row.quantity = data.quantity
        self.db.commit(); self.db.refresh(row)
        return self.to_item(row, goods, sku)

    def delete(self, user_id, cart_id):
        row = self.own(user_id, cart_id)
        self.db.delete(row); self.db.commit()
        return {"message": "删除成功", "id": cart_id}

    def own(self, user_id, cart_id):
        row = self.db.query(Cart).filter(Cart.id == cart_id, Cart.user_id == user_id).first()
        if not row:
            raise ValueError("购物车商品不存在")
        return row

    def find_sku(self, goods, spec):
        if not goods:
            return None
        wanted = set(self.parts(spec))
        for sku in goods.skus or []:
            if set(self.parts(sku.get("spec", ""))) == wanted:
                return sku
        return None

    @staticmethod
    def parts(spec):
        return [part.strip() for part in (spec or "").split("/") if part.strip()]

    @classmethod
    def normalize(cls, spec):
        return " / ".join(cls.parts(spec))

    def to_item(self, row, goods, sku):
        original = sku.get("original_price")
        return {"id": row.id, "goods_id": goods.id, "name": goods.name, "cover_url": goods.cover_url,
                "spec": row.spec, "price": Decimal(str(sku.get("price") or 0)),
                "original_price": Decimal(str(original)) if original is not None else None,
                "quantity": row.quantity, "stock": int(sku.get("stock") or 0)}
