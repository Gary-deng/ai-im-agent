from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
import logging

from .api.auth_router import router as auth_router
from .api.agent_router import router as agent_router
from .api.kb_router import router as kb_router
from .api.pending_router import router as pending_router
from .api.user_router import router as user_router
from .api.chat_router import router as chat_router
from .api.eval_router import router as eval_router
from .api.feedback_router import router as feedback_router
from .api.ws_handler import router as ws_router
from .api.conversation_router import router as conversation_router
from .api.group_router import router as group_router
from .api.moments_router import router as moments_router
from .api.plaza_router import router as plaza_router
from .api.voice_router import router as voice_router
from .api.user_profile_router import router as profile_router
from .api.demo_router import router as demo_router
from .api.summaries_router import router as summary_router
from .memory.db import init_db
from .tasks.scheduler import start_background_tasks
from .config import settings
from .exception_handlers import register_exception_handlers

logger = logging.getLogger(__name__)

app = FastAPI(title="AI-IM Agent v5.3", version="5.3.0")

# 注册异常处理器
register_exception_handlers(app)

# CORS 配置：使用环境变量白名单，避免 allow_origins=["*"] 的安全隐患
# 生产环境通过 ALLOWED_ORIGINS 环境变量覆盖
# 开发期：默认覆盖 Vite 端口滑动范围 5173-5179；生产请通过 ALLOWED_ORIGINS 环境变量收紧
_DEV_FRONTEND_PORTS = range(5173, 5180)
_default_origins: list[str] = []
for port in _DEV_FRONTEND_PORTS:
    _default_origins.append(f"http://localhost:{port}")
    _default_origins.append(f"http://127.0.0.1:{port}")
_default_origins.append("http://localhost:3000")
_default_origins.append("http://127.0.0.1:3000")

allowed_origins = os.getenv("ALLOWED_ORIGINS", ",".join(_default_origins)).split(",")

# 兜底：始终允许任何 localhost/127.0.0.1 来源（仅 dev 友好；env 覆盖时自动失效）
_origin_regex = (
    r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    if "ALLOWED_ORIGINS" not in os.environ
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Content-Type", "Authorization"],
)

# 路由注册
app.include_router(auth_router)
app.include_router(agent_router)
app.include_router(kb_router)
app.include_router(pending_router)
app.include_router(user_router)
app.include_router(chat_router)
app.include_router(eval_router)
app.include_router(feedback_router)
app.include_router(ws_router)
app.include_router(conversation_router)
app.include_router(group_router)
app.include_router(moments_router)
app.include_router(plaza_router)
app.include_router(voice_router)
app.include_router(profile_router)
app.include_router(demo_router)
app.include_router(summary_router)

# 静态文件服务（上传的音频等）
if os.path.exists(settings.UPLOAD_DIR):
    app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


@app.on_event("startup")
async def on_startup():
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    await init_db()
    start_background_tasks()


@app.get("/health")
async def health():
    from .llm_client import has_real_llm
    return {
        "ok": True,
        "version": "5.3.0",
        "llm_mode": "real" if has_real_llm() else "mock",
        "llm_model": settings.OPENAI_MODEL if has_real_llm() else "Mock（未配置 API Key）",
        "base_url": settings.OPENAI_BASE_URL if has_real_llm() else "",
    }