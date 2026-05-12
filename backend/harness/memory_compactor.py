"""Memory Compactor: 长对话自动滚动摘要。

策略：
- 取最近 `recent_limit` 条作为"详细历史"；
- 当 conversation 总消息数 > `summary_after`（即历史很长）时，将更老的部分压缩为一段
  自然语言摘要，缓存在内存中；新消息累积到一定阈值后再重新生成。
- 调用 LLM 失败或无 API Key 时，降级为"截断 + 数量提示"，永不阻塞主流程。
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

import aiosqlite

from ..config import settings
from ..llm_client import get_client, has_real_llm
from ..memory.conversation_store import ConversationStore
from ..memory.db import DB_PATH


# conv_id -> (covered_msg_count_at_offset_boundary, summary_text)
_SUMMARY_CACHE: dict[str, tuple[int, str]] = {}

# 已生成的摘要每增加 N 条新"老消息"就重新摘要一次
_REFRESH_STEP = 8


async def _count_messages(conv_id: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ? OR session_id = ?",
            (conv_id, conv_id),
        )
        row = await cur.fetchone()
    return int(row[0]) if row else 0


def _format_messages_for_summary(messages: list[dict]) -> str:
    lines: list[str] = []
    for m in messages:
        role = m.get("role") or "user"
        content = (m.get("content") or "").strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


async def _llm_summarize(text: str) -> str:
    """调用 LLM 对一段对话做摘要；无 LLM 或失败时降级。"""
    if not text.strip():
        return ""
    if not has_real_llm():
        # 没配 OPENAI_API_KEY 时给一个本地兜底，避免阻塞
        first_lines = text.splitlines()[:6]
        preview = " / ".join(line[:40] for line in first_lines)
        return f"[Mock 摘要] 较早对话包含 {len(text.splitlines())} 条消息，主要片段：{preview}"
    try:
        client = get_client()
        resp = await asyncio.wait_for(
            client.chat.completions.create(
                model=settings.FAST_MODEL or settings.OPENAI_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是对话压缩助手。请将下面这段较早的对话压缩成不超过 4 句话，"
                            "保留关键意图、已确认的事实、待办与未决问题。"
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                temperature=0.1,
                max_tokens=220,
            ),
            timeout=8.0,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception:  # noqa: BLE001
        return f"[摘要生成失败] 较早对话共 {len(text.splitlines())} 条消息。"


async def _get_or_make_summary(
    conv_id: str,
    total_count: int,
    recent_limit: int,
) -> str | None:
    """返回缓存或新生成的摘要，覆盖范围 = 除去最近 recent_limit 条之外的较早消息。"""
    older_count = max(total_count - recent_limit, 0)
    if older_count <= 0:
        return None

    cached = _SUMMARY_CACHE.get(conv_id)
    if cached and cached[0] >= older_count - _REFRESH_STEP and cached[0] <= older_count:
        return cached[1]

    # 取较早的全部消息（offset=recent_limit；ConversationStore.get_by_conversation 已按时间正序 reversed 返回）
    older_msgs = await ConversationStore.get_by_conversation(
        conv_id, limit=older_count, offset=recent_limit
    )
    if not older_msgs:
        return None
    summary = await _llm_summarize(_format_messages_for_summary(older_msgs))
    if summary:
        _SUMMARY_CACHE[conv_id] = (older_count, summary)
    return summary or None


async def build_context_with_summary(
    *,
    session_id: str,
    conversation_id: str | None = None,
    recent_limit: int = 8,
    summary_after: int = 20,
) -> str:
    """返回拼好的上下文字符串：早期摘要 + 最近若干条原文。"""
    conv_id = conversation_id or session_id
    recent = await ConversationStore.get_recent(
        session_id, limit=recent_limit, conversation_id=conversation_id
    )
    total = await _count_messages(conv_id)

    if total <= summary_after:
        return "\n".join(f"{m['role']}: {m['content']}" for m in recent)

    summary = await _get_or_make_summary(conv_id, total, recent_limit)
    blocks: list[str] = []
    if summary:
        blocks.append(f"[早期对话摘要] {summary}")
    blocks.extend(f"{m['role']}: {m['content']}" for m in recent)
    return "\n".join(blocks)


def reset_cache_for_tests() -> None:
    """仅供测试使用。"""
    _SUMMARY_CACHE.clear()


# 允许测试时打桩
def _set_summarizer(fn: Callable[[str], Awaitable[str]]) -> None:
    global _llm_summarize  # noqa: PLW0603
    _llm_summarize = fn  # type: ignore[assignment]
