import os
from pathlib import Path

from dotenv import load_dotenv

from app.utils.config import BASE_DIR


load_dotenv(Path(BASE_DIR).parent / ".env")

GUIDE_ENABLED = os.getenv("GUIDE_ENABLED", "true").lower() in {"true", "1", "yes"}
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY") or os.getenv("QIANWEN_API_KEY", "")
DASHSCOPE_BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").rstrip("/")
GUIDE_MODEL = "qwen-plus"
GUIDE_VOICE_MODEL = os.getenv("GUIDE_VOICE_MODEL", "qwen3.5-omni-flash")
GUIDE_VOICE = os.getenv("GUIDE_VOICE", "Tina")
GUIDE_DRAFT_TTL_SECONDS = int(os.getenv("GUIDE_DRAFT_TTL_SECONDS", "600"))
GUIDE_MAX_TOOL_CALLS = 12
GUIDE_RUN_TIMEOUT_SECONDS = 90
CUSTOMER_SERVICE_CONTACT = os.getenv("CUSTOMER_SERVICE_CONTACT", "").strip()
