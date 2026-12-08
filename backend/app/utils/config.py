"""统一配置入口：进程环境变量优先，其次是 backend/.env.local、backend/.env。

其他模块从这里 import 常量即可，不要在业务代码里散落 os.getenv。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/ 目录：utils -> app -> backend
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env.local")
load_dotenv(BASE_DIR / ".env")

DB_USER = os.getenv("DB_USER", "yd_shop_local")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "15432")
DB_NAME = os.getenv("DB_NAME", "yd_ai_shop_local")

# ---- 七牛云 Kodo ----
QINIU_ACCESS_KEY = os.getenv("QINIU_ACCESS_KEY", "")
QINIU_SECRET_KEY = os.getenv("QINIU_SECRET_KEY", "")
QINIU_BUCKET = os.getenv("QINIU_BUCKET", "")
QINIU_DOMAIN = os.getenv("QINIU_DOMAIN", "").rstrip("/")  # 去掉末尾斜杠，拼 URL 用

# ---- 上传限制 ----
UPLOAD_MAX_SIZE = 5 * 1024 * 1024  # 5MB
UPLOAD_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
UPLOAD_ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

ALIPAY_APP_ID = os.getenv("ALIPAY_APP_ID", "")
ALIPAY_APP_PRIVATE_KEY = os.getenv("ALIPAY_APP_PRIVATE_KEY", "")
ALIPAY_PUBLIC_KEY = os.getenv("ALIPAY_PUBLIC_KEY", "")
ALIPAY_GATEWAY = os.getenv("ALIPAY_GATEWAY", "https://openapi-sandbox.dl.alipaydev.com/gateway.do")
ALIPAY_RETURN_URL = os.getenv("ALIPAY_RETURN_URL", "http://127.0.0.1:8000/orders/alipay/return")
STOREFRONT_ORDERS_URL = os.getenv("STOREFRONT_ORDERS_URL", "http://127.0.0.1:5174/orders")
