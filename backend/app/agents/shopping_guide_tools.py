from typing import Literal

from langchain.tools import ToolRuntime, tool
from pydantic import Field
from typing_extensions import Annotated

from app.schemas.assistant import GuideItem
from app.service.assistant_tool_service import GuideContext


@tool
def search_goods(runtime: ToolRuntime[GuideContext], keyword: Annotated[str, Field(max_length=100)] = "",
                 category_id: int | None = None, min_price: float | None = None, max_price: float | None = None,
                 filters: dict[str, str] | None = None, sort: Literal["default", "sales", "newest"] = "default",
                 limit: Annotated[int, Field(ge=1, le=6)] = 4, change_batch: bool = False) -> dict:
    """查询真实在售商品。预算和规格筛选必须落在同一个有库存SKU；换一批时change_batch=true。"""
    return runtime.context.call("search_goods", locals())


@tool
def get_goods_detail(goods_id: int, runtime: ToolRuntime[GuideContext], spec: str | None = None) -> dict:
    """查询商品真实规格、现价、库存和detail_ref。选择规格后必须再查；spec使用工具原值。"""
    return runtime.context.call("get_goods_detail", locals())


@tool
def add_to_cart(goods_id: int, spec: str, detail_ref: str, runtime: ToolRuntime[GuideContext],
                quantity: Annotated[int, Field(ge=1, le=999)] = 1) -> dict:
    """用户明确加购后执行真实加购。必须传入已查详情的完整规格和detail_ref。"""
    return runtime.context.call("add_to_cart", locals())


@tool
def list_addresses(runtime: ToolRuntime[GuideContext]) -> dict:
    """查询本人地址的编号、城市与脱敏标签。按编号或唯一城市选择address_id，多条时询问。"""
    return runtime.context.call("list_addresses", {})


@tool
def get_cart(runtime: ToolRuntime[GuideContext]) -> dict:
    """查询本人真实购物车。结算前取明确的cart_ids，不得猜测或使用空列表。"""
    return runtime.context.call("get_cart", {})


@tool
def prepare_checkout(runtime: ToolRuntime[GuideContext], source: Literal["direct", "cart"] = "direct",
                     items: list[GuideItem] | None = None, cart_ids: list[int] | None = None,
                     address_id: int | None = None, payment_method: Literal["alipay", "balance"] | None = None,
                     draft_id: str | None = None) -> dict:
    """仅准备待确认卡，不创建订单或扣款。修改地址必须重新调用并传address_id；缺地址返回候选。"""
    return runtime.context.call("prepare_checkout", locals())


@tool
def need_login(runtime: ToolRuntime[GuideContext], reason: str = "checkout") -> dict:
    """需要登录时显示真实登录入口，不编造用户身份。"""
    return runtime.context.call("need_login", {"reason": reason})


@tool
def search_kb(query: str, runtime: ToolRuntime[GuideContext], goods_id: int | None = None,
              limit: Annotated[int, Field(ge=1, le=3)] = 3) -> dict:
    """查询有来源的商品卖点、材质、搭配和使用方法；空结果不能编造，不解释售后政策。"""
    return runtime.context.call("search_kb", locals())


GUIDE_TOOLS = [search_goods, get_goods_detail, add_to_cart, list_addresses, get_cart, prepare_checkout, need_login, search_kb]
