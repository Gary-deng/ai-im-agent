from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict

from ..auth.dependencies import get_current_user_id
from ..memory.agent_store import AgentStore
from ..agent_templates import AGENT_TEMPLATES
from ..memory.kb_store import KbStore

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    name: str
    description: str = ""
    avatar_url: str = ""
    welcome_message: str = "你好！我是你的 AI 助手，有什么可以帮你的？"
    system_prompt: str = ""
    model_id: str = "gpt-4o-mini"
    temperature: float = 0.2
    max_tokens: int = 700
    tools_config: dict = {}
    kb_ids: list[str] = []
    kb_top_k: int = 3
    kb_must_cite: bool = False
    web_search_enabled: bool = False
    web_search_quota: int = 20
    daily_call_budget: int = 200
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
    visibility: str | None = None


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


@router.get("/meta/templates")
async def list_templates():
    """返回内置 Agent 模板列表（用于创建向导）。"""
    return AGENT_TEMPLATES


class PlaygroundRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    agent_id: str
    message: str
    system_prompt: Optional[str] = None


@router.post("/playground")
async def playground(body: PlaygroundRequest, user_id: str = Depends(get_current_user_id)):
    """非流式 Playground 测试接口。"""
    from ..llm_client import get_client, has_real_llm
    from ..config import settings as _settings
    from typing import Optional as _Opt
    agent = await AgentStore.get(body.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    sys_prompt = body.system_prompt or agent.get("system_prompt") or "你是一个助手。"
    model = agent.get("model_id") or _settings.OPENAI_MODEL

    if not has_real_llm():
        return {"reply": f"[Mock] Agent「{agent['name']}」收到：{body.message}\n（未配置 OPENAI_API_KEY，返回 Mock 响应）"}

    client = get_client()
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": body.message},
        ],
        max_tokens=agent.get("max_tokens") or 700,
        temperature=float(agent.get("temperature") or 0.2),
    )
    reply = resp.choices[0].message.content or ""
    return {"reply": reply}
