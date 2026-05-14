from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from ..agent_templates import finalize_agent_payload, list_template_catalog
from ..auth.dependencies import get_current_user_id
from ..harness.builder_agent import (
    BuilderSessionStore,
    draft_agent_profile,
    get_available_tools_meta,
    serialize_builder_session,
)
from ..harness.agent_loop import run_builder_agent
from ..memory.agent_store import AgentStore
from ..memory.kb_store import KbStore
from ..evaluation.eval_logger import EvalLogger

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    name: str
    description: str = ""
    avatar_url: str = ""
    welcome_message: str = "你好！我是你的 AI 助手，有什么可以帮你的？"
    system_prompt: str = ""
    model_id: str = "deepseek-v4-flash"
    temperature: float = 0.2
    max_tokens: int = 4000
    tools_config: dict = Field(default_factory=dict)
    kb_ids: list[str] = Field(default_factory=list)
    kb_top_k: int = 3
    kb_must_cite: bool = False
    web_search_enabled: bool = False
    web_search_quota: int = 20
    daily_call_budget: int = 200
    daily_quota: int = 200
    visibility: str = "private"


class AgentUpdateRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    name: str | None = None
    description: str | None = None
    avatar_url: str | None = None
    welcome_message: str | None = None
    system_prompt: str | None = None
    model_id: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    tools_config: dict | None = None
    kb_ids: list[str] | None = None
    kb_top_k: int | None = None
    kb_must_cite: bool | None = None
    web_search_enabled: bool | None = None
    web_search_quota: int | None = None
    daily_call_budget: int | None = None
    daily_quota: int | None = None
    visibility: str | None = None


class PlaygroundRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    agent_id: str
    message: str
    system_prompt: Optional[str] = None


class BuilderSessionCreateRequest(BaseModel):
    template_key: str | None = None


class BuilderChatRequest(BaseModel):
    builder_session_id: str
    message: str
    selected_kb_ids: list[str] = Field(default_factory=list)


class BuilderConfirmRequest(BaseModel):
    builder_session_id: str
    draft: dict | None = None


class BuilderPreviewRequest(BaseModel):
    builder_session_id: str
    draft: dict
    message: str


@router.get("")
async def list_agents(user_id: str = Depends(get_current_user_id)):
    return await AgentStore.list_by_owner(user_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_agent(
    body: AgentCreateRequest,
    user_id: str = Depends(get_current_user_id),
):
    data = body.model_dump()
    return await AgentStore.create(owner_id=user_id, data=data)


# ── 静态路径优先：必须在 /{agent_id} 之前注册，否则会被通配路由吞掉 ──

@router.get("/meta/templates")
async def list_templates():
    return list_template_catalog()


@router.get("/meta/tools")
async def list_tool_meta():
    return get_available_tools_meta()


@router.get("/meta/kbs")
async def list_builder_kbs(user_id: str = Depends(get_current_user_id)):
    return await KbStore.list_kbs(user_id)


@router.get("/meta/models")
async def list_available_models():
    """
    返回当前后端 LLM provider 可用的模型清单（用于 Agent 创建页的模型下拉）。
    根据 settings.OPENAI_BASE_URL 自动识别厂商（智谱/DeepSeek/Moonshot/OpenAI 等）。
    """
    from ..llm_providers import get_current_provider
    return get_current_provider()


@router.get("/{agent_id}")
async def get_agent(agent_id: str, user_id: str = Depends(get_current_user_id)):
    agent = await AgentStore.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    return agent


@router.put("/{agent_id}")
async def update_agent(
    agent_id: str,
    body: AgentUpdateRequest,
    user_id: str = Depends(get_current_user_id),
):
    agent = await AgentStore.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    if agent["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限修改此 Agent")
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    return await AgentStore.update(agent_id, data)


@router.post("/{agent_id}/pause")
async def toggle_pause(agent_id: str, user_id: str = Depends(get_current_user_id)):
    agent = await AgentStore.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    if agent["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限")
    new_status = "paused" if agent["status"] == "active" else "active"
    await AgentStore.set_status(agent_id, new_status)
    return {"status": new_status}


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: str, user_id: str = Depends(get_current_user_id)):
    agent = await AgentStore.get(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    if agent["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限")
    await AgentStore.set_status(agent_id, "deleted")


@router.get("/{agent_id}/stats")
async def agent_stats(agent_id: str, user_id: str = Depends(get_current_user_id)):
    return await AgentStore.get_stats(agent_id)


@router.post("/builder/sessions")
async def create_builder_session(
    body: BuilderSessionCreateRequest,
    user_id: str = Depends(get_current_user_id),
):
    record = BuilderSessionStore.create(user_id=user_id, template_key=body.template_key)
    return serialize_builder_session(record)


@router.post("/builder/chat")
async def builder_chat(
    body: BuilderChatRequest,
    user_id: str = Depends(get_current_user_id),
):
    record = BuilderSessionStore.get(body.builder_session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Builder 会话不存在")
    if record["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限访问该 Builder 会话")

    draft = draft_agent_profile(
        current_draft=record["draft"],
        latest_user_message=body.message,
        template_key=record.get("template_key"),
        selected_kb_ids=body.selected_kb_ids,
    )

    stream_chunks: list[str] = []

    async def _ws_send(payload: dict):
        if payload.get("type") == "agent_reply_chunk" and payload.get("text"):
            stream_chunks.append(payload["text"])

    await run_builder_agent(
        session_id=body.builder_session_id,
        user_id=user_id,
        message=body.message,
        ws_send=_ws_send,
        eval_logger=EvalLogger(),
    )
    reply = "".join(stream_chunks).strip() or "我已经更新了草案，你可以继续补充或直接确认创建。"

    messages = record["messages"]
    messages.append({"role": "user", "content": body.message})
    messages.append({"role": "assistant", "content": reply})

    updated = BuilderSessionStore.update(
        body.builder_session_id,
        draft=draft,
        messages=messages,
    )
    return serialize_builder_session(updated)


@router.post("/builder/confirm", status_code=status.HTTP_201_CREATED)
async def confirm_builder_agent(
    body: BuilderConfirmRequest,
    user_id: str = Depends(get_current_user_id),
):
    record = BuilderSessionStore.get(body.builder_session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Builder 会话不存在")
    if record["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限访问该 Builder 会话")

    draft = body.draft or record["draft"]
    payload = finalize_agent_payload(draft)
    return await AgentStore.create(owner_id=user_id, data=payload)


@router.post("/builder/preview")
async def preview_builder_agent(
    body: BuilderPreviewRequest,
    user_id: str = Depends(get_current_user_id),
):
    from ..config import settings as _settings
    from ..llm_client import get_client, has_real_llm

    record = BuilderSessionStore.get(body.builder_session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Builder 会话不存在")
    if record["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权访问该 Builder 会话")

    payload = finalize_agent_payload(body.draft)
    sys_prompt = payload.get("system_prompt") or "你是一个助手。"
    model = payload.get("model_id") or _settings.OPENAI_MODEL

    if not has_real_llm():
        return {
            "reply": (
                f"[Mock 预览] {payload.get('name') or '未命名 Agent'} 收到：{body.message}\n"
                "当前是创建前预览模式，未实际创建 Agent，因为系统尚未配置真实 LLM。"
            )
        }

    client = get_client()
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": body.message},
        ],
        max_tokens=payload.get("max_tokens") or 4000,
        temperature=float(payload.get("temperature") or 0.2),
    )
    reply = resp.choices[0].message.content or ""
    return {"reply": reply}


@router.post("/playground")
async def playground(body: PlaygroundRequest, user_id: str = Depends(get_current_user_id)):
    from ..config import settings as _settings
    from ..llm_client import get_client, has_real_llm

    agent = await AgentStore.get(body.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    sys_prompt = body.system_prompt or agent.get("system_prompt") or "你是一个助手。"
    # 自动降级：若 agent.model_id 不在当前 provider 模型清单里，fallback 到 settings.OPENAI_MODEL
    from ..llm_providers import resolve_model
    model = resolve_model(agent.get("model_id"))

    if not has_real_llm():
        return {"reply": f"[Mock] Agent「{agent['name']}」收到：{body.message}\n（未配置 OPENAI_API_KEY，返回 Mock 响应）"}

    client = get_client()
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": body.message},
        ],
        max_tokens=agent.get("max_tokens") or 4000,
        temperature=float(agent.get("temperature") or 0.2),
    )
    reply = resp.choices[0].message.content or ""
    return {"reply": reply}


@router.post("/playground/stream")
async def playground_stream(
    body: PlaygroundRequest,
    user_id: str = Depends(get_current_user_id),
):
    """
    Playground 流式版：用 SSE 边推边返回，首字延迟 < 1s，体感比一次性返回快很多。
    协议：text/event-stream，每条事件 `data: {"delta": "..."}\\n\\n`，结束发 `data: [DONE]\\n\\n`。
    """
    import json
    from fastapi.responses import StreamingResponse
    from ..llm_client import get_client, has_real_llm
    from ..llm_providers import resolve_model

    agent = await AgentStore.get(body.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    sys_prompt = body.system_prompt or agent.get("system_prompt") or "你是一个助手。"
    model = resolve_model(agent.get("model_id"))
    max_tokens = int(agent.get("max_tokens") or 4000)
    temperature = float(agent.get("temperature") or 0.2)
    agent_name = agent["name"]
    user_message = body.message

    async def event_generator():
        if not has_real_llm():
            mock = f"[Mock] Agent「{agent_name}」收到：{user_message}\n（未配置 OPENAI_API_KEY）"
            yield f"data: {json.dumps({'delta': mock}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return
        try:
            client = get_client()
            stream = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': f'{type(e).__name__}: {e}'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 关掉 nginx 缓冲（若有）
        },
    )
