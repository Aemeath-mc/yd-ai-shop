from fastapi import APIRouter, File, UploadFile

from app.service import upload_service

router = APIRouter(prefix="/common", tags=["common"])


@router.post("/upload")
async def upload(file: UploadFile = File(...), folder: str = "uploads"):
    # 接收文件 + 目录前缀，校验和上传全部交给 service
    # 返回 {key, hash, url, size}，前端拿 url 直接回显图片
    return await upload_service.upload_image(file, folder)
