"""Agent Loop: dynamic tool assembly and multi-step tool execution."""

import json
import re
import time
import uuid
import asyncio
import inspect

import aiosqlite
from ..config import settings
from ..llm_client import get_client, has_real_llm
from ..memory.conversation_store import ConversationStore
from ..memory.agent_store import AgentStore
from ..memory.db import DB_PATH
from ..memory.pending_store import PendingStore
from ..memory.user_profile_store import UserProfileStore
from ..tools.escalation_tools import escalate_to_human
from ..tools.im_tools import send_reply
from ..tools.knowledge_tools import search_knowledge_base as _search_kb_legacy
from ..tools.memory_tools import get_user_profile
from ..tools.summary_tools import summarize_conversation
from ..tools.translation_tools import translate_text
from ..kb.retriever import search as kb_search
from .tool_assembler import assemble_tools, build_system_prompt
from .tool_registry import get_tool
from .builder_agent import get_builder_agent_config
from .memory_compactor import build_context_with_summary

client = get_client()

# ── 默认工具 Schema（无 Agent 配置时的回退）────────────────────────────────
_DEFAULT_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_user_profile",
            "description": "Get user's language and communication style",
            "parameters": {"type": "object", "properties": {"user_id": {"type": "string"}}, "required": ["user_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Search KB for product policies and FAQs",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_conversation",
            "description": "Summarize recent chat context",
            "parameters": {"type": "object", "properties": {"session_id": {"type": "string"}}, "required": ["session_id"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "translate_text",
            "description": "Translate text to target language",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "target_lang": {"type": "string"}},
                "required": ["text", "target_lang"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "Create human support ticket for unresolved issues",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "user_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["session_id", "user_id", "reason"],
            },
        },
    },
]


async def _run_tool(
    name: str,
    args: dict,
    agent_id: str | None,
    invocation_id: str | None,
    kb_ids: list[str],
    user_id: str | None = None,
) -> str:
    """执行工具，支持「需审批工具」自动写入 pending_actions。"""
    # 若有 agent_id，检查该工具是否需要审批
    if agent_id:
        spec = get_tool(name)
        if spec and spec.require_approval:
            # 确保 payload 里有 user_id，以便审批后执行时使用
            payload_with_uid = {**args}
            if user_id:
                payload_with_uid["user_id"] = user_id  # 始终用真实 user_id，覆盖 LLM 可能生成的假 ID
            action_id = await PendingStore.enqueue(
                agent_id=agent_id,
                action_type=name,
                payload=payload_with_uid,
                invocation_id=invocation_id,
                expires_in_seconds=86400,
            )
            return f"ACTION_PENDING:{action_id} 操作已提交，等待人工确认后执行。"

    # 直接执行
    if name == "get_user_profile":
        return json.dumps(await get_user_profile(args["user_id"]), ensure_ascii=False)
    if name == "search_knowledge_base":
        query = args.get("query", "")
        if kb_ids:
            results = await kb_search(kb_ids, query, top_k=3)
        else:
            results = await _search_kb_legacy(query, top_k=3)
        return json.dumps(results, ensure_ascii=False)
    if name == "summarize_conversation":
        return await summarize_conversation(args["session_id"], limit=30)
    if name == "translate_text":
        return await translate_text(args["text"], args["target_lang"])
    if name == "escalate_to_human":
        result = await escalate_to_human(args["session_id"], args["user_id"], args["reason"])
        return json.dumps(result, ensure_ascii=False)
    if name == "web_search":
        from ..tools.web_search_tool import web_search
        return await web_search(args.get("query", ""))

    # 群聊工具
    if name == "list_user_groups":
        if "user_id" not in args and user_id:
            args["user_id"] = user_id
        from ..tools.group_tools import list_user_groups
        result = await list_user_groups(args["user_id"])
        return json.dumps(result, ensure_ascii=False)
    if name == "summarize_group_chat":
        from ..tools.group_tools import summarize_group_chat
        return await summarize_group_chat(args["group_id"], int(args.get("limit", 50)))

    # 社交发帖（require_approval 的兜底：已在上方 if agent_id 块处理，这里只处理非审批路径）
    if name in ("post_to_moments", "post_to_plaza", "send_summary_to_group"):
        if "user_id" not in args and user_id:
            args["user_id"] = user_id

    # 通过通用 ToolRegistry 执行扩展工具
    spec = get_tool(name)
    if spec:
        # 自动注入 agent_id 和 user_id（如果 handler 需要）
        sig = inspect.signature(spec.handler)
        call_args = {**args}
        if "agent_id" in sig.parameters and "agent_id" not in call_args:
            call_args["agent_id"] = agent_id
        if "user_id" in sig.parameters and "user_id" not in call_args:
            call_args["user_id"] = user_id
        result = await asyncio.wait_for(
            spec.handler(**call_args),
            timeout=settings.TOOL_TIMEOUT_SECONDS,
        )
        if isinstance(result, (dict, list)):
            return json.dumps(result, ensure_ascii=False)
        return str(result)
    return f"未知工具: {name}"


async def run_agent_with_config(
    session_id: str,
    user_id: str,
    message: str,
    ws_send,
    eval_logger,
    agent_cfg: dict,
    conversation_id: str | None = None,
) -> dict:
    start = time.perf_counter()
    invocation_id = str(uuid.uuid4())
    agent_id = agent_cfg.get("id")
    tool_schemas = assemble_tools(agent_cfg)
    system_prompt = build_system_prompt(agent_cfg)
    kb_ids: list[str] = agent_cfg.get("kb_ids") or []
    # 自动降级：若 agent.model_id 不在当前 provider 模型清单里，fallback 到 settings.OPENAI_MODEL
    from ..llm_providers import resolve_model
    model = resolve_model(agent_cfg.get("model_id"))
    temperature = float(agent_cfg.get("temperature") or 0.2)
    max_tokens = int(agent_cfg.get("max_tokens") or 4000)

    # ── (4 号) 默认把用户画像注入 system prompt，无需 Agent 主动调用工具 ──
    if not agent_cfg.get("is_builder_agent") and user_id:
        try:
            profile = await UserProfileStore.get(user_id)
            system_prompt = system_prompt + build_user_profile_block(profile)
        except Exception:  # noqa: BLE001 - 画像注入是增益，失败不阻塞主流程
            pass

    # ── (3 号) 使用滚动摘要，避免长对话直接被 limit=8 截断 ──
    context = await build_context_with_summary(
        session_id=session_id,
        conversation_id=conversation_id,
        recent_limit=8,
        summary_after=20,
    )
    tools_called: list[str] = []
    kb_hits: list[dict] = []  # 6 号：收集 search_knowledge_base 命中，便于事后引用校验
    reply = ""

    if has_real_llm():
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"历史上下文:\n{context or '无'}\n\n当前消息:\n{message}"},
        ]

        direct_reply: str | None = None
        for _ in range(4):
            resp = await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
                tool_choice="auto" if tool_schemas else None,
                temperature=temperature,
                max_tokens=500,
            )
            choice = resp.choices[0].message
            asst_msg: dict = {"role": "assistant", "content": choice.content or ""}
            # DeepSeek 推理模型要求 reasoning_content 必须在多轮对话中回传
            reasoning = getattr(choice, "reasoning_content", None)
            if reasoning:
                asst_msg["reasoning_content"] = reasoning
            if choice.tool_calls:
                asst_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in choice.tool_calls
                ]
            messages.append(asst_msg)

            if not choice.tool_calls:
                direct_reply = (choice.content or "").strip()
                break

            for tc in choice.tool_calls:
                name = tc.function.name
                args = json.loads(tc.function.arguments or "{}")
                tools_called.append(name)
                await ws_send({"type": "tool_call_start", "tool": name, "session_id": session_id})
                output = await _run_tool(name, args, agent_id, invocation_id, kb_ids, user_id=user_id)
                await ws_send({"type": "tool_call_done", "tool": name, "session_id": session_id})
                # 6 号：记录知识库命中，用于事后引用校验
                if name == "search_knowledge_base":
                    try:
                        hits = json.loads(output)
                        if isinstance(hits, list):
                            kb_hits.extend(hits)
                    except Exception:  # noqa: BLE001
                        pass
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

        if direct_reply is not None:
            reply = direct_reply or "我暂时无法生成有效回复。"
            await ws_send({"type": "agent_reply_chunk", "text": reply, "session_id": session_id})
        else:
            stream = await client.chat.completions.create(
                model=model,
                stream=True,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=messages + [{"role": "user", "content": "请基于已有信息，给出最终简洁回复。"}],
            )
            chunks: list[str] = []
            async for part in stream:
                delta = part.choices[0].delta.content if part.choices else None
                if delta:
                    chunks.append(delta)
                    await ws_send({"type": "agent_reply_chunk", "text": delta, "session_id": session_id})
            reply = "".join(chunks).strip() or "我暂时无法生成有效回复。"
    else:
        reply = (
            f"（{agent_cfg.get('name', 'Agent Builder')} · Mock）我已根据你的输入整理出初步建议。\n"
            f"当前消息：{message}\n"
            f"历史摘要：{context[:160] if context else '无'}"
        )
        await ws_send({"type": "agent_reply_chunk", "text": reply, "session_id": session_id})

    # ── (6 号) kb_must_cite=True 时，对回复做事后引用校验，无引用则追加温和提醒 ──
    if (
        agent_cfg.get("kb_must_cite")
        and kb_hits
        and reply
        and not _reply_contains_citation(reply)
    ):
        warning = "\n\n（提示：本次回答未明确引用知识库来源，建议人工复核或追问要求引用具体段落。）"
        reply = reply + warning
        await ws_send({"type": "agent_reply_chunk", "text": warning, "session_id": session_id})

    await ws_send({"type": "agent_reply_done", "session_id": session_id, "text": reply})
    total_latency = (time.perf_counter() - start) * 1000

    turn_id = await eval_logger.log_turn(
        session_id=session_id,
        user_message=message,
        route="agent_loop",
        intent=None,
        classifier_confidence=None,
        tools_called=tools_called,
        total_latency_ms=total_latency,
        route_latency_ms=0,
        agent_id=agent_id,
        conversation_id=conversation_id,
    )
    return {"reply": reply, "turn_id": turn_id, "tools_called": tools_called}


async def run_agent(
    session_id: str,
    user_id: str,
    message: str,
    ws_send,
    eval_logger,
    agent_id: str | None = None,
    conversation_id: str | None = None,
) -> str:
    agent_cfg: dict | None = None
    if agent_id:
        agent_cfg = await AgentStore.get(agent_id)

    # 配额检查：每日最大调用次数
    if agent_cfg and agent_id:
        daily_quota = int(agent_cfg.get("daily_quota") or 0)
        if daily_quota > 0:
            today = __import__("datetime").date.today().isoformat()
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    "SELECT COUNT(*) FROM agent_invocation_logs WHERE agent_id=? AND DATE(created_at)=?",
                    (agent_id, today),
                )
                row = await cur.fetchone()
                count = row[0] if row else 0
            if count >= daily_quota:
                quota_msg = f"今日该 Agent 调用已达上限（{daily_quota}次/天），明日再试。"
                await ws_send({"type": "agent_reply_chunk", "text": quota_msg, "session_id": session_id})
                await ws_send({"type": "agent_reply_done", "session_id": session_id, "text": quota_msg})
                return invocation_id

    if not agent_cfg:
        agent_cfg = {
            "id": "default-agent",
            "name": "默认 Agent",
            "system_prompt": "你是 IM 场景深度推理助手。可按需调用工具解决问题。完成分析后给出简洁可执行答复。",
            "model_id": settings.OPENAI_MODEL,
            "temperature": 0.2,
            "max_tokens": 4000,
            "tools_config": {
                "read_user_profile": True,
                "read_knowledge_base": True,
                "summarize": True,
                "translate": True,
                "escalate_to_human": True,
            },
            "kb_ids": [],
        }

    result = await run_agent_with_config(
        session_id=session_id,
        user_id=user_id,
        message=message,
        ws_send=ws_send,
        eval_logger=eval_logger,
        agent_cfg=agent_cfg,
        conversation_id=conversation_id,
    )
    await send_reply(result["reply"], session_id=session_id, conversation_id=conversation_id)
    return result["turn_id"]


# ── 4 号：用户画像注入 system prompt 的纯函数（便于测试 + 复用） ─────────
def build_user_profile_block(profile: dict | None) -> str:
    """根据 user_profile 生成一段拼到 system_prompt 末尾的画像描述。

    profile 缺失或为空 dict 时返回空串，调用方无需自己判空。
    """
    if not profile:
        return ""
    lang = profile.get("language_preference") or "zh"
    style = profile.get("communication_style") or "casual"
    keywords = profile.get("keywords") or []
    kw_part = ("，常用关键词：" + ", ".join(keywords[:5])) if keywords else ""
    return (
        "\n\n【用户画像（自动注入）】\n"
        f"- 语言偏好：{lang}\n"
        f"- 沟通风格：{style}{kw_part}\n"
        "请据此调整回复语气与语言。"
    )


# ── 6 号：判断 Agent 回复是否带有"引用知识库"的痕迹 ──────────────────────
_CITATION_MARKERS = (
    "根据知识库",
    "知识库中",
    "文档显示",
    "文档中",
    "来源：",
    "来源:",
    "依据：",
    "依据:",
    "引用：",
    "引用:",
    "参考资料",
    "[doc:",
    "[chunk_",
    "（出处",
    "(出处",
)


def _reply_contains_citation(reply: str) -> bool:
    if not reply:
        return False
    return any(marker in reply for marker in _CITATION_MARKERS)


async def run_builder_agent(
    session_id: str,
    user_id: str,
    message: str,
    ws_send,
    eval_logger,
) -> dict:
    return await run_agent_with_config(
        session_id=session_id,
        user_id=user_id,
        message=message,
        ws_send=ws_send,
        eval_logger=eval_logger,
        agent_cfg=get_builder_agent_config(),
    )
