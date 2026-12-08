from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db.postgres import Base, engine
from app.router.books import router as books_router
from app.router.admin.admins import router as admins_router
from app.router.common.upload import router as upload_router
from app.router.admin.users import router as users_router
from app.router.admin.banners import router as banners_router
from app.router.banners import router as frontend_banners_router
from app.router.admin.categories import router as categories_router
from app.router.categories import router as frontend_categories_router
from app.router.admin.goods import router as goods_router
from app.router.goods import router as frontend_goods_router
from app.router.admin.orders import router as orders_router
from app.router.admin.regions import router as regions_router
from app.router.admin.dashboard import router as dashboard_router
from app.router.users import router as storefront_users_router
from app.router.regions import router as storefront_regions_router
from app.router.cart import router as cart_router
from app.router.addresses import router as addresses_router
from app.router.orders import router as storefront_orders_router
from app.router.wallet import router as wallet_router
from app.router.favorites import router as favorites_router
from app.router.assistant import router as assistant_router
from app.router.support import router as support_router
from app.router.admin.support import router as admin_support_router
from app.router.admin.support_knowledge import router as admin_support_knowledge_router
from app.router.admin.analytics import router as analytics_router
from app.router.tracking import router as tracking_router


# 创建数据库表
Base.metadata.create_all(bind=engine)

app = FastAPI()
app.mount('/demo-assets', StaticFiles(directory=Path(__file__).resolve().parent / 'static/demo'), name='demo-assets')
app.include_router(books_router)
app.include_router(admins_router)
app.include_router(upload_router)
app.include_router(users_router)
app.include_router(banners_router)
app.include_router(frontend_banners_router)
app.include_router(categories_router)
app.include_router(frontend_categories_router)
app.include_router(goods_router)
app.include_router(frontend_goods_router)
app.include_router(orders_router)
app.include_router(regions_router)
app.include_router(dashboard_router)
app.include_router(storefront_users_router)
app.include_router(storefront_regions_router)
app.include_router(cart_router)
app.include_router(addresses_router)
app.include_router(storefront_orders_router)
app.include_router(wallet_router)
app.include_router(favorites_router)
app.include_router(assistant_router)
app.include_router(support_router)
app.include_router(admin_support_router)
app.include_router(admin_support_knowledge_router)
app.include_router(analytics_router)
app.include_router(tracking_router)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
