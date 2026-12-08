"""文件上传服务：七牛云 Kodo。

分层说明：
  路由只负责接文件，校验/拼接 key/调七牛/拼 URL 都在这里，
  以后头像、商品图、轮播图都能复用同一个函数（换 folder 即可）。
"""

import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from qiniu import Auth, put_data

from app.utils.config import (
    QINIU_ACCESS_KEY,
    QINIU_BUCKET,
    QINIU_DOMAIN,
    QINIU_SECRET_KEY,
    UPLOAD_ALLOWED_EXT,
    UPLOAD_ALLOWED_TYPES,
    UPLOAD_MAX_SIZE,
)

# Auth 只需要 key/secret，创建一次复用即可
_auth = Auth(QINIU_ACCESS_KEY, QINIU_SECRET_KEY)

_FOLDER_PATTERN = re.compile(r"^[a-z0-9_-]{1,20}$")


def _ensure_configured() -> None:
    """配置缺失时给明确报错，而不是让七牛返回看不懂的 401。"""
    missing = [
        name
        for name, value in (
            ("QINIU_ACCESS_KEY", QINIU_ACCESS_KEY),
            ("QINIU_SECRET_KEY", QINIU_SECRET_KEY),
            ("QINIU_BUCKET", QINIU_BUCKET),
            ("QINIU_DOMAIN", QINIU_DOMAIN),
        )
        if not value
    ]
    if missing:
        raise HTTPException(status_code=500, detail=f"七牛云配置缺失：{', '.join(missing)}")


async def upload_image(file: UploadFile, folder: str = "uploads") -> dict:
    """上传一张图片到七牛，返回 key / hash / url / size。

    Args:
        file: FastAPI 接收到的上传文件。
        folder: 存储目录前缀，例如 avatar、product、banner，默认 uploads。
    """
    _ensure_configured()

    # 1. 目录前缀只允许小写字母数字和横线，避免拼出奇怪的 key
    if not _FOLDER_PATTERN.match(folder):
        raise HTTPException(status_code=400, detail="folder 只能是小写字母、数字、下划线或横线，最长 20 位")

    # 2. 类型校验：以浏览器上报的 content-type 为准
    if file.content_type not in UPLOAD_ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的图片类型：{file.content_type}，仅支持 jpg/png/gif/webp",
        )

    # 3. 读入内存并校验大小（5MB 以内，一次性读没问题）
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    if len(data) > UPLOAD_MAX_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"图片不能超过 {UPLOAD_MAX_SIZE // 1024 // 1024}MB",
        )

    # 4. 生成不重复的 key：目录/uuid.扩展名，避免同名覆盖
    ext = Path(file.filename or "").suffix.lower()
    if ext not in UPLOAD_ALLOWED_EXT:
        ext = ".jpg"  # 类型已校验过，扩展名异常时兜底
    key = f"{folder}/{uuid.uuid4().hex}{ext}"

    # 5. 生成上传凭证并上传；qiniu 是同步 SDK，丢到线程池里跑，别阻塞事件循环
    token = _auth.upload_token(QINIU_BUCKET, key, 3600)
    ret, info = await run_in_threadpool(put_data, token, key, data)

    if info.status_code != 200 or not ret:
        raise HTTPException(status_code=502, detail=f"七牛上传失败：{info}")

    return {
        "key": ret["key"],
        "hash": ret.get("hash"),
        # 域名直接取配置：七牛测试域名只支持 http（https 会 403），
        # 以后绑了自定义域名，只改 .env 里的 QINIU_DOMAIN 即可，代码不用动
        "url": f"{QINIU_DOMAIN}/{ret['key']}",
        "size": len(data),
    }
