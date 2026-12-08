# 云东AI购 · 运营后台

在已有 FastAPI 用户、轮播、管理员登录及七牛云上传功能上，补齐商品分类、SKU 商品、订单主从表、真实省市区和数据看板。后台界面采用 React、Ant Design、Vite，位于与后端同级的 `frontend-admin/`；商城前台位于 `frontend-web/`。

## 本机开发（不依赖原云服务器）

Git 仓库只提供项目源码、配置模板和演示数据生成脚本。本机密钥、账号密码、订单和知识库备份、上传原文、验收截图、日志和独立的历史练习不随仓库分发。下文提到的 `submission/` 资料仅在原机器或自行取得的备份中可用；从 Git 克隆后可按以下步骤生成演示数据。

本机版使用 Docker Desktop（Linux 容器）中的 PostgreSQL 和客服 Milvus，分别只监听 `127.0.0.1:15432` 和 `127.0.0.1:19530`。两者使用独立命名卷 `yd-ai-shop-local_pgdata` 和 `yd-ai-shop-local_milvusdata`，不连接原云服务器。本地数据库和演示账号密码位于已忽略的 `backend/.env.local`；向量化和 AI 对话仍使用后端配置的通义服务，不是完全离线模式。

在项目根目录打开 PowerShell：

```powershell
.\Start-LocalShop.ps1             # 日常启动，保留数据，不重复造订单
.\Start-LocalShop.ps1 -RestartBackend  # 修改模型密钥后，重启本项目 API 和客服 Worker
.\Start-LocalShop.ps1 -Stop       # 只停本项目的服务，不删除数据卷
```

首次在新机器部署：准备项目的 `FastAPI_env` Python 环境及两个前端的 npm 依赖，将 `backend/.env.local.example` 复制为 `backend/.env.local`，填写随机数据库密码、两种演示登录密码和 JWT 签名密钥，再执行 `.\Start-LocalShop.ps1 -SeedDemo`。已有环境不要覆盖 `.env.local`。可用 `-PythonPath` 指定 Python 解释器。不要运行旧的大批量种子脚本或 `--reset-demo`。重复运行 `-SeedDemo` 不会重置已有账号或重复下单。

商城：`http://127.0.0.1:5174`，演示账号 `demo01`、`demo02`、`demo03` 使用 `LOCAL_DEMO_USER_PASSWORD`；运营后台：`http://127.0.0.1:5173`，管理员 `local_admin` 使用 `LOCAL_DEMO_ADMIN_PASSWORD`。三个用户各有一笔演示订单，分别为待付款、待发货、待收货。余额交易仅为本机模拟，不调用支付宝。

本地客服已启用。管理入口 `http://127.0.0.1:5173/knowledge`，账号 `local_admin`。启动器一并管理知识入库及对话 Worker；不会在日常启动时重新恢复或发布资料。日志在 `.local-run`；不要删除数据卷或运行 `docker compose down -v`。

**已恢复的内容：** `submission/support-backup-20261022` 中的 4 份技术验收资料、4 个版本及 4 个切片已恢复；原文独立保存在 `data/customer-service-local/uploads`。它们均为禁用草稿，不是售后政策。后台「检索测试」选择具体版本：索引未就绪时查本地原文，索引就绪后才做语义检索；不选版本只查正式资料。

**恢复语义检索：** 迁移验收时，通义对 `text-embedding-v3` 和 `qwen-plus` 均返回免费额度耗尽（`AllocationQuota.FreeTierOnly`），未自动开通付费。4 个版本保留原文和切片，没有可用向量。恢复模型额度后，进入知识库 →「管理」→「重试」逐份重建；若更换后端 Key，先运行上面的 `-RestartBackend`。无需重导资料或重建商城。即使索引就绪也不会自动发布。新机恢复流程及备份方法见 `客服功能启动与使用.md`。

## 原部署运行说明

使用现有 `FastAPI_env` Python 环境，在 `backend` 中运行 `python main.py`。首次部署先安装 `pip install -r requirements.txt`，配置 PostgreSQL 与 `backend/.env` 的七牛云参数。

依次执行 `python scripts/apply_remaining_schema.py`、`python scripts/seed_remaining.py`，创建剩余模块表并导入样例；后者不会覆盖已有商品。显式使用 `--reset-demo` 才会先备份并重置本项目业务表，管理员与区划保持。原有练习表保留。

在 `frontend-admin` 中执行 `npm install`、`npm run dev`，访问 http://127.0.0.1:5173。默认教学管理员为 `admin / admin123`；`npm run build` 生成构建产物。API 文档为 http://127.0.0.1:8000/docs。

## 前台埋点与后台展示

商城 `frontend-web` 采集页面浏览、可见商品卡曝光、商品点击、成功加载的详情和结算页访问。成功加购及下单由服务端业务接口写入（含 AI 导购加购与确认下单），重复确认同一订单不重复计数。浏览事件批量上报 `POST /tracking/events`，每条 UUID 去重，短暂失败最多重试三次；不阻断正常购物。

启动后端会自动创建独立 `tracking_event` 表。后台「经营分析中心 → 经营数据证据 → 前台埋点」显示 PV、UV、会话、每日趋势、页面排行、商品曝光/点击/浏览/加购和同会话顺序漏斗。查询接口 `GET /admin/analytics/traffic` 仅允许管理员，沿用顶部日期，查看刚发生的行为请选择今天并点击「刷新埋点」。历史浏览数据不会补造，成功下单不表示支付成功。

统计使用服务器接收时间及北京时间自然日，匿名访客 ID 在浏览器本地保存，会话 ID 保存在标签页存储，不等同真实人数。只保存规范化路径和商品/订单 ID，不采集查询参数、搜索原文、手机号、地址、聊天内容、IP 或登录令牌。前台埋点可以被拦截或伪造，仅供运营参考；完整口径见页面说明。专项检查：`cd backend` 后执行 `python scripts/verify_tracking.py`。

## 业务规则

- 分类仅一级、二级；一级清空筛选属性，有子类或商品不能直接删除。
- 商品只挂二级分类，规格和 SKU 存为 JSON，校验所有组合且不重复，最低价自动计算，已有订单只能下架。
- 订单沿用现有 `orders` 与 `order_item`，商品名称、价格、规格、地址均保存快照；待发货可发货，待发货/待收货的余额订单可退款。行锁与单次事务防止重复退款。
- 省市区导入课程参考数据，34 个省级节点，共3432条；支持三级校验、防环及祖先保留搜索。数据为课程数据集，不声明实时最新。
- 看板按东八区自然日统计，GMV 仅含待发货、待收货和已完成，近七日无订单补零。
- 所有后台业务接口校验管理员 JWT；前端 token 仅保留在当前会话。图片调用公共七牛云上传接口并立即预览；商品详情使用 Markdown 编辑器。

## 商城前台商品查询

`GET /goods` 无需登录，供首页热销榜、新品区和商品列表共用。只返回已上架且一级、二级分类均启用的商品。

| 参数 | 含义 |
| --- | --- |
| `page` / `limit` | 页码和每页条数，默认 1 / 12，最多每页 100 条 |
| `keyword` | 商品名称关键词，支持与其他条件组合；空白表示不限 |
| `category_id` | 一级分类包含其二级分类商品；二级分类只查当前分类 |
| `sort` | `default` 综合排序（ID 降序）、`sales` 历史销量降序、`newest` 发布时间降序；相同值按 ID 降序 |
| `filters` | JSON 字符串，例如 `{"颜色":"黑色","尺码":"M"}`；仅用于二级分类，属性和值必须来自该分类的 `filter_attrs` |

响应包含 `total`、`page`、`limit`、`items` 和 `filter_attrs`。`total` 为所有条件筛选后、分页前的总数；`filter_attrs` 返回当前二级分类的完整筛选选项，供页面动态生成颜色、尺码等筛选项。多个规格条件必须匹配同一个 SKU。商品卡片包含 ID、名称、副标题、分类 ID、封面、最低价、历史销量和发布时间。

调用示例：`/goods?sort=sales&limit=8`（热销榜）、`/goods?sort=newest&limit=8`（新品）、`/goods?category_id=2&keyword=耳机&page=1&limit=12`（分类搜索）。在 Swagger 的 `filters` 输入框直接填写 JSON；通过浏览器地址传递时需进行 URL 编码。清空 `filters` 或传 `{}` 取消规格限制。

使用现有 Python 环境运行 `python backend/scripts/verify_storefront_goods.py` 可验证组合筛选、SKU 精确匹配、排序和分页。验证数据在事务结束时回滚，不保留到业务表。

## 商城前台到支付

商城前台按第 21 章第十二项统一到 `frontend-web/`，使用 React、Vite，主题色 `#e1251b`，灰色顶栏、红色分类导航及白色商品卡片。包含首页热销/新品、分类和规格筛选、关键词搜索、商品图集与详情、购物车、地址、确认订单、订单、收藏和余额。启动命令为 `cd frontend-web` 后执行 `npm install`、`npm run dev`，访问 `http://127.0.0.1:5174`。原 `frontend/` 仅保留启动转发脚本，兼容已有启动习惯；实际源代码与依赖均位于 `frontend-web/`。

前台接口包括 `/users/login`、`/users/register`、`/goods`、`/cart`、`/addresses` 和 `/orders`。余额下单会在一个事务中校验库存、扣减 SKU 库存、保存商品与地址快照、扣除余额并写入 `balance_logs`；支付宝下单先创建待付款订单，`POST /orders/{id}/pay/alipay` 在配置支付宝沙箱密钥后返回收银台跳转地址，回跳 `/orders/alipay/return` 再完成订单状态更新。已按后续授权完成一笔 0.01 元支付宝沙箱付款验证。

会员中心地址为 `http://127.0.0.1:5174/wallet`，包含余额、充值、余额明细、订单和收藏入口。`GET /wallet` 返回当前用户余额和最近 100 条记录；`POST /wallet/recharge` 接收 `amount`（大于 0、最多两位小数、单次最多 1000000 元），按课程练习直接增加余额并记录流水；此功能不对接外部资金充值。`GET /wallet/logs?limit=50` 查询本人的流水，最多 100 条。余额更新使用数据库行锁，金额与流水在同一事务中保存。

`GET /favorites` 查询当前用户收藏的在售商品；`POST /favorites` 接收 `goods_id` 加入收藏，重复提交不新增记录；`POST /favorites/{goods_id}/delete` 取消本人收藏。商品详情页可收藏或取消收藏，会员中心的“我的收藏”可查看列表。

支付宝 SDK 已列入 `backend/requirements.txt`。沙箱 APPID、应用私钥和支付宝公钥已保存到本地 `backend/.env`，该文件由 `.gitignore` 排除，不要将密钥写入前端或配置模板。密钥支持完整 PEM 或单行正文，私钥兼容 PKCS#1 和 PKCS#8；在环境变量中可用 `\n` 表示换行。可选配置为 `ALIPAY_GATEWAY`、`ALIPAY_RETURN_URL` 和 `STOREFRONT_ORDERS_URL`；修改参数后须完全重启后端，以免热重载子进程沿用旧环境变量。密钥缺失或格式无效时，支付接口返回明确提示，不修改订单状态。

当前支付流程：本人待付款订单调用 `POST /orders/{id}/pay/alipay` → 后端 RSA2 签名并返回沙箱 `pay_url` → 前端跳转收银台 → 支付宝回跳 `http://127.0.0.1:8000/orders/alipay/return` → 校验应用 ID、签名、金额与订单状态 → 更新为待发货 → 302 跳转 `http://localhost/user/orders`。同步回跳未携带 `trade_status` 时，由后端通过 SDK 查询交易并验证响应签名，再确认成功状态。重复回调不重复更新；发起支付时不扣余额、不改变待付款状态。文档提到的生产异步通知属于后续上线完善范围。

使用指定回跳地址时，在 `frontend-web` 目录执行 `npm run dev:alipay`，启动只监听本机的 80 端口前台服务，从 `http://localhost` 登录并操作。已有 `5174` 端口服务可保留，但不同主机名和端口的登录状态不共享，应从同一地址完成登录、下单、支付与回跳。离线验证不会访问支付宝或修改业务数据库。离线检查命令为在 `backend` 执行 `python scripts/verify_alipay_sandbox.py`。

已完成支付宝沙箱付款验证：付款后服务端查询到 `TRADE_SUCCESS`，测试订单由待付款变为待发货，并保存支付宝支付时间。商城余额未变动。具体交易号、订单号和截图仅留在本机验收记录中。

支付宝配置模板为 `backend/.env.alipay.example`，将相应字段合并到已有 `.env`，保留原有上传与数据库配置。此次验证通过 Python 编译、前台构建、钱包及收藏接口联调和浏览器实际操作：4 个并发充值均正确累计，5 种非法金额被拒绝，用户间余额流水与收藏隔离，重复收藏不新增记录；浏览器中验证注册后会员入口、充值余额与明细刷新、商品收藏及取消收藏。所有临时验证账号与流水均清理。

## 参考与交付

第 21 章第十二、十三项的需求对应、验证和真实浏览器截图见 `submission/chapter12-13.md`。会员入口统一为 `/user/orders`、`/user/addresses`、`/user/favorites`、`/user/wallet` 和 `/user/profile`，原有短地址继续兼容。

订单新增状态 `7 / pending_review / 待评价`，保留既有状态编码。本人待收货订单调用 `POST /orders/{id}/receive` 后进入待评价；列表和详情都能打开评价弹窗，为每个订单商品选择 1–5 星并填写评语。`POST /orders/{id}/reviews` 接收 `items: [{order_item_id, rating, content}]`，所有商品一次提交，成功后订单进入已完成。服务端校验用户归属、订单状态、完整商品集合及重复提交，并使用订单行锁和评价明细唯一约束。

`GET /goods/{id}/reviews?page=1&limit=10` 无需登录，返回评价总数及头像、昵称、星级、订单规格快照、评语和时间，商品详情的“评价”页签展示这些字段；没有评价显示空状态。新建 `goods_reviews` 表在启动 `backend/main.py` 时自动创建，不重置既有业务表。后台状态筛选、状态标签和 GMV 已同步支持待评价。

在 `backend` 执行 `python scripts/verify_chapter12_13.py` 运行 13 组隔离验收，使用临时内存数据库，覆盖评价与收货、鉴权、边界和重复提交、选中购物车下单及取消恢复库存、余额重复支付保护。另有 17 组支付宝离线回归检查；两套检查均不发起真实支付。

按飞书《20_综合项目周：云东AI购·云东运营后台》和课程公开参考项目 https://gitee.com/laozhaoai/yd_ai_shop 实现；复用其中相关 React 页面、样式和真实区划数据，已适配本地原有字段、登录协议与数据库。本项目的客服与知识库是独立模块，见上方本机开发说明。

作业截图、接口实测记录和需求步骤记录见 `submission/`。备份存放于 `backend/data/backups/`，含原始业务记录，仅供本地恢复，不上传作业平台。
## AI 导购与语音

商城导购地址：`http://127.0.0.1:5174/assistant`。采用 LangChain `create_agent` 与通义 `qwen-plus` 查询真实商品；语音输入和输出采用用户指定的 `qwen3.5-omni-flash`，不使用浏览器内置语音识别替代。

语音流程：点击右上角“通话” → 浏览器允许麦克风 → 说出需求 → 再次点击结束录音（最长30秒）→ Omni 转写为文字 → 导购查询商品并回复 → Omni 朗读经过校验的回复。“语音回复”控制语音输入后的自动播报，也可点击“播报回复”手动播放；再次录音会停止原有播报。录音只在用户点击后采集，结束或离开页面释放麦克风，不持久化原始录音。麦克风需要本机 localhost / 127.0.0.1 或 HTTPS 安全上下文。

后端读取 `backend/.env`，兼容现有 `QIANWEN_API_KEY`，也可配置 `DASHSCOPE_API_KEY`；地域与 `DASHSCOPE_BASE_URL` 必须一致。模板见 `backend/.env.example`，不要覆盖已有支付宝、数据库和上传配置。`GUIDE_VOICE_MODEL` 默认 `qwen3.5-omni-flash`，`GUIDE_VOICE` 默认 `Tina`，`GUIDE_ENABLED=false` 可关闭导购接口。客服联系方式使用真实的 `CUSTOMER_SERVICE_CONTACT`，留空时明确显示暂未接入，不虚构客服或售后政策。知识库默认空，导入格式见 `data/assistant_kb/README.md`。

首次启动在后端环境安装 `backend/requirements.txt`，执行 `python backend/scripts/init_assistant.py` 创建导购及对话持久化表，不重置已有业务数据；随后在 `backend` 执行 `python -m uvicorn main:app --host 127.0.0.1 --port 8000`，在 `frontend-web` 执行 `npm run dev`。若沿用支付宝的 localhost 回跳配置，前台使用已有 `npm run dev:alipay`，从 `http://localhost/assistant` 访问。

商品卡、地址候选、购物车和确认卡来自工具结果。推荐不足3件如实显示；预算和属性必须匹配同一有库存 SKU。选择规格时查询真实现价库存；加购具有请求幂等保护。登录恢复只继承本人匿名会话中的公开商品信息，不自动执行之前的交易意图。准备下单不创建订单、不扣库存、不扣余额；修改地址、规格、数量、支付方式会更新卡片并使旧卡失效。唯一提交按钮为“确认下单并支付”，点击后服务端再次校验并以事务创建订单。直接购买不会清掉无关购物车商品，重复确认复用同一订单。支付宝页面打开失败时保留待付款订单，从订单页继续支付。

验证入口：`python backend/scripts/verify_assistant.py` 使用隔离内存数据库检查导购交易和语音边界；`python backend/scripts/verify_storefront_goods.py` 检查真实 PostgreSQL 的规格、预算过滤，测试数据回滚；`python backend/scripts/verify_chapter12_13.py` 与 `python backend/scripts/verify_alipay_sandbox.py` 回归已有商城和支付逻辑。前台在 `frontend-web` 执行 `npm run build`。

可选真实模型联调：`python backend/scripts/verify_assistant_live.py --voice` 会调用通义搜索、生成测试语音并回传转写，使用配置的模型额度，但不加购、创建订单或发起付款，结束后清理临时对话记录。实际麦克风、扬声器和浏览器权限需在本机点击通话体验。过期会话可用 `python backend/scripts/cleanup_assistant.py` 清理，真实订单与支付记录保留。根目录原有 `app.py` / `app.html` 独立语音示例保留，商城集成从 `/assistant` 使用。

