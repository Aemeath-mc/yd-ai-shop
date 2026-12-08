from sqlalchemy.dialects.postgresql import insert

from app.models.favorite import Favorite
from app.models.goods import Goods


class FavoriteService:
    def __init__(self, db):
        self.db = db

    def list(self, user_id):
        goods = (self.db.query(Goods).join(Favorite, Favorite.goods_id == Goods.id)
                 .filter(Favorite.user_id == user_id, Goods.is_on_shelf.is_(True))
                 .order_by(Favorite.id.desc()).all())
        return {"items": goods}

    def add(self, user_id, goods_id):
        goods = self.db.query(Goods.id).filter(Goods.id == goods_id, Goods.is_on_shelf.is_(True)).first()
        if not goods:
            raise ValueError("商品不存在或已下架")
        statement = insert(Favorite).values(user_id=user_id, goods_id=goods_id)
        self.db.execute(statement.on_conflict_do_nothing(constraint="uq_favorites_user_goods"))
        self.db.commit()
        return {"message": "收藏成功"}

    def remove(self, user_id, goods_id):
        self.db.query(Favorite).filter(Favorite.user_id == user_id, Favorite.goods_id == goods_id).delete()
        self.db.commit()
        return {"message": "已取消收藏"}
