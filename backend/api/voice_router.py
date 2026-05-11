"""语音消息路由：上传音频 + Whisper 转写占位。"""

import os
import uuid

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from ..auth.dependencies import get_current_user_id
from ..config import settings
from ..memory.db import DB_PATH

router = APIRouter(prefix="/voice", tags=["voice"])

ALLOWED_AUDIO = {"webm", "ogg", "mp3", "m4a", "wav"}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_voice(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    ext = (file.filename or "audio.webm").rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_AUDIO:
        raise HTTPException(status_code=400, detail=f"不支持的音频格式: .{ext}")

    voice_dir = os.path.join(settings.UPLOAD_DIR, "voice")
    os.makedirs(voice_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{ext}"
    save_path = os.path.abspath(os.path.join(voice_dir, filename))

    content = await file.read()
    async with aiofiles.open(save_path, "wb") as f:
        await f.write(content)

    # Whisper 转写（占位：真实场景调用 openai.audio.transcriptions.create）
    transcript = ""
    duration_secs = 0.0
    from ..llm_client import has_real_llm
    if has_real_llm():
        try:
            from ..llm_client import get_client
            # 注意：openai Python SDK 语音接口使用同步 IO，此处演示实现
            # 生产环境应改用 asyncio.to_thread 或专用异步库
            import asyncio
            async def _transcribe():
                client = get_client()
                with open(save_path, "rb") as audio_f:
                    result = await asyncio.to_thread(
                        lambda: client.audio.transcriptions.create(
                            model="whisper-1", file=audio_f
                        )
                    )
                return result.text
            transcript = await _transcribe()
        except Exception as e:
            transcript = f"[转写失败: {e}]"

    # 写入 DB
    import aiosqlite
    voice_id = str(uuid.uuid4())
    file_url = f"/uploads/voice/{filename}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO voice_messages(id,message_id,file_url,duration_secs,transcript,transcript_status) VALUES(?,?,?,?,?,?)",
            (voice_id, "", file_url, duration_secs, transcript, "done" if transcript else "pending"),
        )
        await db.commit()

    return {
        "voice_id": voice_id,
        "file_url": file_url,
        "transcript": transcript,
        "duration_secs": duration_secs,
    }
