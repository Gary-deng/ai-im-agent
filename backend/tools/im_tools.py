from ..memory.conversation_store import ConversationStore


async def get_conversation_history(session_id: str, limit: int = 10) -> list[dict]:
    return await ConversationStore.get_recent(session_id, limit=limit)


async def send_reply(
    text: str,
    session_id: str,
    ws_send=None,
    turn_id: str | None = None,
    conversation_id: str | None = None,
) -> str:
    await ConversationStore.add_message(
        session_id=session_id,
        role="assistant",
        content=text,
        conversation_id=conversation_id,
        sender_type="agent",
    )
    return "ok"
