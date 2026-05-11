import asyncio

from openai import AsyncOpenAI

from ..config import settings
from ..tools.escalation_tools import escalate_to_human
from ..tools.im_tools import get_conversation_history, send_reply
from ..tools.knowledge_tools import search_knowledge_base
from ..tools.memory_tools import get_user_profile
from ..tools.summary_tools import summarize_conversation
from ..tools.translation_tools import detect_language, translate_text

client = AsyncOpenAI(
    api_key=settings.OPENAI_API_KEY or "EMPTY",
    base_url=settings.OPENAI_BASE_URL,
)


async def stream_to_ws_text(text: str, session_id: str, ws_send, turn_id: str | None = None) -> str:
    for token in text.split():
        await ws_send({"type": "agent_reply_chunk", "text": token + " ", "session_id": session_id})
    await ws_send(
        {
            "type": "agent_reply_done",
            "session_id": session_id,
            "turn_id": turn_id,
            "text": text,
        }
    )
    return text


def _build_fast_reply_messages(message: str, history: list[dict], profile: dict, kb_hits: list[dict]) -> list[dict]:
    style = profile.get("communication_style", "casual")
    preferred_lang = profile.get("language_preference", "zh")
    kb_context = "\n".join(item["text"] for item in kb_hits) if kb_hits else "N/A"
    system = (
        "You are an IM assistant.\n"
        f"Preferred language: {preferred_lang}\n"
        f"Communication style: {style}\n"
        "If [KB Context] is provided, answer based on it.\n"
        "If the answer is not in [KB Context], explicitly say you are not sure.\n"
        "Do not fabricate product policy or procedure.\n"
        "Keep response concise for instant messaging."
    )
    history_msgs = [{"role": m["role"], "content": m["content"]} for m in history[-5:]]
    return [
        {"role": "system", "content": system},
        *history_msgs,
        {"role": "user", "content": f"[KB Context]\n{kb_context}\n\n[Message]\n{message}"},
    ]


async def _stream_openai_reply(
    message: str,
    history: list[dict],
    profile: dict,
    kb_hits: list[dict],
    session_id: str,
    ws_send,
) -> str:
    if not settings.OPENAI_API_KEY:
        # No API key: fallback to deterministic local reply.
        if kb_hits:
            text = f"根据知识库，{kb_hits[0]['text']}"
        else:
            prefix = "您好，" if profile.get("communication_style") == "formal" else ""
            text = f"{prefix}我理解你的意思：{message}"
        return await stream_to_ws_text(text, session_id, ws_send)

    response = await client.chat.completions.create(
        model=settings.FAST_MODEL,
        messages=_build_fast_reply_messages(message, history, profile, kb_hits),
        stream=True,
        temperature=0.2,
        max_tokens=512,
    )
    parts: list[str] = []
    async for chunk in response:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            parts.append(delta)
            await ws_send({"type": "agent_reply_chunk", "text": delta, "session_id": session_id})
    await ws_send({"type": "agent_reply_done", "session_id": session_id, "text": "".join(parts).strip()})
    return "".join(parts).strip() or "我暂时没有生成有效回复。"


async def fast_reply(message: str, session_id: str, user_id: str, ws_send) -> dict:
    profile, history, kb_hits = await asyncio.gather(
        get_user_profile(user_id),
        get_conversation_history(session_id, limit=5),
        search_knowledge_base(message, top_k=2),
    )
    text = await _stream_openai_reply(message, history, profile, kb_hits, session_id, ws_send)
    await send_reply(text=text, session_id=session_id, ws_send=ws_send)
    return {"tools": ["get_user_profile", "get_conversation_history", "search_knowledge_base", "send_reply"]}


async def fast_translate(message: str, session_id: str, user_id: str, ws_send) -> dict:
    profile, lang = await asyncio.gather(
        get_user_profile(user_id),
        detect_language(message),
    )
    target = profile.get("language_preference", "zh")
    translated = await translate_text(message, target_lang=target)
    text = f"[源语言:{lang}] [原文]{message}\n[译文]{translated}"
    await stream_to_ws_text(text, session_id, ws_send)
    await send_reply(text=text, session_id=session_id, ws_send=ws_send)
    return {"tools": ["get_user_profile", "detect_language", "translate_text", "send_reply"]}


async def fast_summarize(message: str, session_id: str, user_id: str, ws_send) -> dict:
    _ = message, user_id
    summary = await summarize_conversation(session_id, limit=30)
    text = f"对话摘要：\n{summary}"
    await stream_to_ws_text(text, session_id, ws_send)
    await send_reply(text=text, session_id=session_id, ws_send=ws_send)
    return {"tools": ["summarize_conversation", "send_reply"]}


async def fast_escalate(message: str, session_id: str, user_id: str, ws_send) -> dict:
    ticket = await escalate_to_human(session_id=session_id, user_id=user_id, reason=message)
    text = f"已为你创建工单 {ticket['ticket_id']}，人工客服会尽快联系你。"
    await stream_to_ws_text(text, session_id, ws_send)
    await send_reply(text=text, session_id=session_id, ws_send=ws_send)
    return {"tools": ["escalate_to_human", "send_reply"]}


FAST_PATH_HANDLERS = {
    "reply": fast_reply,
    "translate": fast_translate,
    "summarize": fast_summarize,
    "escalate": fast_escalate,
}
