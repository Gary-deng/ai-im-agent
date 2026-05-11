"""Agent Loop：支持动态 agent_id 配置 + 动态工具组装。"""

import json
import time
import uuid

import aiosqlite
from ..config import settings
from ..llm_client import get_client, has_real_llm
from ..memory.conversation_store import ConversationStore
from ..memory.agent_store import AgentStore
from ..memory.db import DB_PATH
from ..memory.pending_store import PendingStore
from ..tools.escalation_tools import escalate_to_human
from ..tools.im_tools import send_reply
from ..tools.knowledge_tools import search_knowledge_base as _search_kb_legacy
from ..tools.memory_tools import get_user_profile
from ..tools.summary_tools import summarize_conversation
from ..tools.translation_tools import translate_text
from ..kb.retriever import search as kb_search
from .tool_assembler import assemble_tools, build_system_prompt
from .tool_registry import get_tool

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
            if user_id and "user_id" not in payload_with_uid:
                payload_with_uid["user_id"] = user_id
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
        result = await spec.handler(**args)
        if isinstance(result, (dict, list)):
            return json.dumps(result, ensure_ascii=False)
        return str(result)
    return f"未知工具: {name}"


async def run_agent(
    session_id: str,
    user_id: str,
    message: str,
    ws_send,
    eval_logger,
    agent_id: str | None = None,
    conversation_id: str | None = None,
) -> str:
    start = time.perf_counter()
    invocation_id = str(uuid.uuid4())

    # 加载 Agent 配置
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

    # 动态工具集
    tool_schemas = assemble_tools(agent_cfg) if agent_cfg else _DEFAULT_TOOL_SCHEMAS
    system_prompt = build_system_prompt(agent_cfg) if agent_cfg else (
        "你是 IM 场景深度推理助手。可按需调用工具解决问题。完成分析后给出简洁可执行答复。"
    )
    kb_ids: list[str] = (agent_cfg.get("kb_ids") or []) if agent_cfg else []
    model = (agent_cfg.get("model_id") or settings.OPENAI_MODEL) if agent_cfg else settings.OPENAI_MODEL
    temperature = float((agent_cfg.get("temperature") or 0.2)) if agent_cfg else 0.2
    max_tokens = int((agent_cfg.get("max_tokens") or 700)) if agent_cfg else 700

    # 拉取历史上下文
    history = await ConversationStore.get_recent(
        session_id, limit=8, conversation_id=conversation_id
    )
    context = "\n".join(f"{m['role']}: {m['content']}" for m in history)

    tools_called: list[str] = []
    reply = ""

    if has_real_llm():
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"历史上下文:\n{context or '无'}\n\n当前消息:\n{message}"},
        ]

        direct_reply: str | None = None  # 无工具调用时 LLM 的直接回答

        # Tool-use 循环（最多 4 轮）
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
            # 手动构建 assistant message，避免 model_dump 带入 refusal 等未知字段
            asst_msg: dict = {"role": "assistant", "content": choice.content or ""}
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
                # LLM 直接给出回答（无工具调用），保存并结束循环
                direct_reply = (choice.content or "").strip()
                break

            for tc in choice.tool_calls:
                name = tc.function.name
                args = json.loads(tc.function.arguments or "{}")
                # 自动注入 user_id（如果工具需要但 LLM 未填）
                if "user_id" in (tool_schema.get("function", {}).get("parameters", {}).get("properties", {})
                                  for tool_schema in tool_schemas
                                  if tool_schema.get("function", {}).get("name") == name):
                    pass  # 判断略过，直接在 _run_tool 里注入
                tools_called.append(name)
                await ws_send({"type": "tool_call_start", "tool": name, "session_id": session_id})
                output = await _run_tool(name, args, agent_id, invocation_id, kb_ids, user_id=user_id)
                await ws_send({"type": "tool_call_done", "tool": name, "session_id": session_id})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

        if direct_reply is not None:
            # 直接回答：作为一整块流式输出（保持前端渲染一致性）
            reply = direct_reply or "我暂时无法生成有效回复。"
            await ws_send({"type": "agent_reply_chunk", "text": reply, "session_id": session_id})
        else:
            # 工具执行完毕后，再做最终流式回复
            stream = await client.chat.completions.create(
                model=model,
                stream=True,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=messages + [{"role": "user", "content": "请根据以上工具结果，给出最终简洁回复。"}],
            )
            chunks: list[str] = []
            async for part in stream:
                delta = part.choices[0].delta.content if part.choices else None
                if delta:
                    chunks.append(delta)
                    await ws_send({"type": "agent_reply_chunk", "text": delta, "session_id": session_id})
            reply = "".join(chunks).strip() or "我暂时无法生成有效回复。"
    else:
        # 本地 Mock 回复
        agent_name = (agent_cfg.get("name") or "助手") if agent_cfg else "助手"
        reply = (
            f"（{agent_name} · 深度推理模式）我已结合上下文分析你的请求。\n"
            f"当前消息：{message}\n"
            f"历史摘要：{context[:160] if context else '无'}"
        )
        await ws_send({"type": "agent_reply_chunk", "text": reply, "session_id": session_id})
        tools_called = []

    await ws_send({"type": "agent_reply_done", "session_id": session_id, "text": reply})
    await send_reply(reply, session_id=session_id, conversation_id=conversation_id)

    total_latency = (time.perf_counter() - start) * 1000

    # 写入调用日志
    turn_id = await eval_logger.log_turn(
        session_id=session_id,
        user_message=message,
        route="agent_loop",
        intent=None,
        classifier_confidence=None,
        tools_called=tools_called + ["send_reply"],
        total_latency_ms=total_latency,
        route_latency_ms=0,
        agent_id=agent_id,
        conversation_id=conversation_id,
    )
    return turn_id
