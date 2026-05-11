import asyncio
import os

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel

from ..auth.dependencies import get_current_user_id
from ..config import settings
from ..kb.pipeline import index_document
from ..memory.kb_store import KbStore

router = APIRouter(prefix="/kb", tags=["knowledge-base"])

ALLOWED_TYPES = {"pdf", "txt", "md", "docx"}


class KbCreateRequest(BaseModel):
    name: str
    description: str = ""


@router.get("")
async def list_kbs(user_id: str = Depends(get_current_user_id)):
    return await KbStore.list_kbs(user_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_kb(body: KbCreateRequest, user_id: str = Depends(get_current_user_id)):
    return await KbStore.create_kb(user_id, body.name, body.description)


@router.get("/{kb_id}/documents")
async def list_documents(kb_id: str, user_id: str = Depends(get_current_user_id)):
    kb = await KbStore.get_kb(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return await KbStore.list_documents(kb_id)


@router.post("/{kb_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    kb = await KbStore.get_kb(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: .{ext}")

    # 保存到本地（用 uuid 前缀避免同名文件覆盖）
    import uuid as _uuid
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    safe_name = f"{kb_id}_{_uuid.uuid4().hex[:8]}_{file.filename}"
    save_path = os.path.abspath(os.path.join(settings.UPLOAD_DIR, safe_name))
    async with aiofiles.open(save_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    # 写入 DB
    doc = await KbStore.add_document(
        kb_id=kb_id,
        filename=file.filename or "untitled",
        file_type=ext,
        file_url=save_path,
        file_size_bytes=len(content),
    )

    # 异步索引（后台任务，不阻塞响应）
    asyncio.create_task(index_document(doc["id"]))

    return doc


@router.delete("/{kb_id}/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    kb_id: str, doc_id: str,
    user_id: str = Depends(get_current_user_id),
):
    doc = await KbStore.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    # 删除物理文件
    file_path = doc.get("file_url", "")
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    # 删除 DB 记录（含 chunks，向量存于 chunks 表，一并清除）
    await KbStore.delete_document(doc_id)


@router.get("/{kb_id}/search")
async def search_kb(
    kb_id: str, q: str, top_k: int = 3,
    user_id: str = Depends(get_current_user_id),
):
    from ..kb.retriever import search
    results = await search([kb_id], q, top_k=top_k)
    return results
