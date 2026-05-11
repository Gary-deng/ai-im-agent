from ..memory.conversation_store import ConversationStore


async def summarize_conversation(session_id: str, limit: int = 20) -> str:
    messages = await ConversationStore.get_recent(session_id, limit=limit)
    if not messages:
        return "当前会话暂无可总结内容。"
    joined = " ".join(m["content"] for m in messages if m["role"] == "user")
    return f"本轮主要讨论：{joined[:120]}"
