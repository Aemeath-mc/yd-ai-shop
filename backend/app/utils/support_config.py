import os
from pathlib import Path

from app.utils.assistant_config import DASHSCOPE_API_KEY, DASHSCOPE_BASE_URL
from app.utils.config import BASE_DIR

ENABLED = os.getenv("SUPPORT_ENABLED", "true").lower() in {"1", "true", "yes"}
MODEL = os.getenv("SUPPORT_MODEL", "qwen-plus")
MILVUS_URI = os.getenv("SUPPORT_MILVUS_URI", "http://127.0.0.1:19530")
MILVUS_TOKEN = os.getenv("SUPPORT_MILVUS_TOKEN", "")
MILVUS_DB = os.getenv("SUPPORT_MILVUS_DB", "default")
COLLECTION = os.getenv("SUPPORT_MILVUS_COLLECTION", "yd_support_kb_v1")
EMBEDDING_MODEL = os.getenv("SUPPORT_EMBEDDING_MODEL", "text-embedding-v3")
DIM = int(os.getenv("SUPPORT_EMBEDDING_DIM", "1024"))
UPLOAD_DIR = (Path(BASE_DIR) / os.getenv("SUPPORT_UPLOAD_DIR", "../data/customer-service/uploads")).resolve()
MAX_UPLOAD = int(os.getenv("SUPPORT_MAX_UPLOAD_MB", "20")) * 1024 * 1024
SERVICE_HOURS = os.getenv("SUPPORT_SERVICE_HOURS", "")
HOTLINE = os.getenv("SUPPORT_HOTLINE", "")
CAPABILITIES = {"support.agent", "support.supervisor", "support.kb.manage", "support.kb.publish"}
FINGERPRINT = f"{EMBEDDING_MODEL}:{DIM}:cosine:v1"
