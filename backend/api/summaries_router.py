import json
import aiosqlite
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from openai import AsyncOpenAI

from ..auth.dependencies import get_current_user_id
from ..config import settings
from ..memory.summary_store import SummaryStore
from ..memory.db import DB_PATH

router = APIRouter(prefix="/summary", tags=["summary"])


# ── 请求模型 ──────────────────────────────────────────
class CreateSessionRequest(BaseModel):
    title: str
    source_type: str = "free"  # 'conversation', 'group', 'free'
    source_ids: list[str] = []
    source_names: list[str] = []
    invite_user_ids: list[str] = []


class InviteRequest(BaseModel):
    user_ids: list[str]


class SendMessageRequest(BaseModel):
    content: str


class GenerateRequest(BaseModel):
    pass  # 使用已有的 source 信息重新生成


# ── 辅助函数 ──────────────────────────────────────────
async def _fetch_source_messages(source_type: str, source_ids: list[str], limit: int = 200) -> list[dict]:
    """获取指定来源的聊天记录"""
    messages = []
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        for cid in source_ids:
            if source_type == "group":
                cur = await db.execute(
                    """SELECT m.*, u.nickname as sender_name FROM messages m
                       LEFT JOIN users u ON m.sender_id = u.id
                       WHERE m.conversation_id = ? AND m.is_deleted = 0
                       ORDER BY m.created_at ASC LIMIT ?""",
                    (cid, limit))
            else:
                cur = await db.execute(
                    """SELECT m.*, u.nickname as sender_name FROM messages m
                       LEFT JOIN users u ON m.sender_id = u.id
                       WHERE m.conversation_id = ? AND m.is_deleted = 0
                       ORDER BY m.created_at ASC LIMIT ?""",
                    (cid, limit))
            rows = await cur.fetchall()
            for row in rows:
                messages.append(dict(row))
    return messages


async def _call_llm_summary(messages: list[dict], title: str, source_names: list[str]) -> str:
    """调用 LLM 生成结构化总结"""
    if not messages:
        return "所选聊天记录为空，无法生成总结。"

    # 格式化聊天记录
    chat_lines = []
    for m in messages:
        sender = m.get("sender_name") or m.get("sender_id", "未知")
        role_tag = "用户" if m.get("sender_type") == "user" else ("助手" if m.get("sender_type") == "agent" else "系统")
        content = m.get("content", "")
        chat_lines.append(f"[{role_tag}] {sender}: {content}")

    chat_text = "\n".join(chat_lines)

    source_desc = "、".join(source_names) if source_names else title

    system_prompt = """你是一个专业的企业沟通总结助手。请根据提供的聊天记录生成一份结构化的智能总结。

要求：
1. 使用中文输出
2. 总结应该包含以下结构（用 Markdown 格式）：
   - **核心议题**：本次沟通讨论了哪些主要话题
   - **关键结论**：达成了哪些共识或决定
   - **待办事项**：有哪些需要跟进的事项（如有）
   - **重点关注**：需要特别关注的问题或风险（如有）
3. 语言简洁清晰，每条要点不超过2行
4. 保持客观，不加主观评价
5. 总字数控制在500字以内"""

    user_prompt = f"""请总结以下来自"{source_desc}"的聊天记录：

---
{chat_text[:12000]}
---

请按结构化格式输出总结。"""

    if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.strip():
        # Mock 模式：返回模拟总结
        return _mock_summary(messages, title, source_names)

    try:
        client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL)
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}],
            temperature=0.3,
            max_tokens=1500)
        return resp.choices[0].message.content or "总结生成失败，请重试。"
    except Exception as e:
        # LLM 调用失败时返回降级总结
        return _fallback_summary(messages, title, source_names, str(e))


def _mock_summary(messages: list[dict], title: str, source_names: list[str]) -> str:
    source_desc = "、".join(source_names) if source_names else title
    msg_count = len(messages)
    users = list(set(m.get("sender_name") or m.get("sender_id", "?") for m in messages))[:5]
    user_list = "、".join(users)

    return f"""## 📋 {source_desc} 的智能总结

> 💡 当前为 Mock 模式（未配置 LLM API Key），以下为基于消息统计的模拟总结。

**核心议题**
- 本次共 {msg_count} 条消息，参与人：{user_list}
- 请配置 LLM API Key 以生成真实智能总结

**关键结论**
- （Mock 模式 - 配置 API Key 后将自动生成真实总结）

**待办事项**
- 请在 `.env` 文件中配置 `OPENAI_API_KEY` 以启用完整功能
"""


def _fallback_summary(messages: list[dict], title: str, source_names: list[str], error: str) -> str:
    source_desc = "、".join(source_names) if source_names else title
    msg_count = len(messages)
    users = list(set(m.get("sender_name") or m.get("sender_id", "?") for m in messages))[:5]
    user_list = "、".join(users)

    return f"""## 📋 {source_desc} 的智能总结

> ⚠️ 智能总结生成遇到问题，以下为基础统计信息。

**核心议题**
- 本次共 {msg_count} 条消息
- 参与人：{user_list}

**说明**
- 抱歉，AI 总结生成暂时不可用（{error[:80]}）
- 请检查 LLM API Key 配置后重试

**待办事项**
- 点击"重新生成"按钮再次尝试
"""


async def _call_llm_chat(session_id: str, user_message: str, summary_content: str) -> str:
    """基于总结内容进行追问对话"""
    if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.strip():
        return f"[Mock 模式] 对于您的问题「{user_message}」，我需要基于上述总结内容来回答。请配置 LLM API Key 以获得真实的智能问答体验。"

    try:
        client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL)
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": f"你是一个企业智能总结的追问助手。用户会基于以下总结内容提问，请参考总结内容进行回答。如果问题超出总结范围，请诚实说明。\n\n## 当前总结\n{summary_content[:4000]}"},
                {"role": "user", "content": user_message}],
            temperature=0.3,
            max_tokens=1000)
        return resp.choices[0].message.content or "抱歉，我无法处理这个问题。"
    except Exception as e:
        return f"抱歉，追问功能暂时不可用（{str(e)[:100]}）"


# ── API 端点 ──────────────────────────────────────────
@router.get("/sessions")
async def list_sessions(user_id: str = Depends(get_current_user_id)):
    sessions = await SummaryStore.list_by_user(user_id)
    return {"sessions": sessions}


@router.post("/sessions")
async def create_session(body: CreateSessionRequest, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.create(
        creator_id=user_id,
        title=body.title,
        source_type=body.source_type,
        source_ids=body.source_ids,
        source_names=body.source_names)
    if body.invite_user_ids:
        await SummaryStore.invite(session["id"], body.invite_user_ids)
        session = await SummaryStore.get(session["id"])
    return {"ok": True, "session": session}


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="总结会话不存在")
    messages = await SummaryStore.get_messages(session_id)
    session["messages"] = messages
    return {"session": session}


@router.post("/sessions/{session_id}/generate")
async def generate_summary(session_id: str, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="总结会话不存在")

    # 更新状态为生成中
    await SummaryStore.update(session_id, status="generating")

    try:
        source_type = session.get("source_type", "free")
        source_ids = session.get("source_ids", [])

        if source_type == "free" or not source_ids:
            # 自由主题：直接基于标题生成
            summary = await _generate_free_topic_summary(session)
        else:
            # 基于聊天记录生成
            messages = await _fetch_source_messages(source_type, source_ids)
            summary = await _call_llm_summary(messages, session["title"], session.get("source_names", []))

        await SummaryStore.update(session_id, status="completed", summary_content=summary)
    except Exception as e:
        await SummaryStore.update(session_id, status="failed", summary_content=f"生成失败: {str(e)[:200]}")
        raise HTTPException(status_code=500, detail=f"总结生成失败: {str(e)}")

    updated = await SummaryStore.get(session_id)
    messages = await SummaryStore.get_messages(session_id)
    updated["messages"] = messages
    return {"ok": True, "session": updated}


async def _generate_free_topic_summary(session: dict) -> str:
    """自由主题总结——基于标题和用户输入的消息生成"""
    messages = await SummaryStore.get_messages(session["id"])
    user_inputs = [m["content"] for m in messages if m["role"] == "user"]

    if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.strip():
        return f"""## 📋 {session['title']}

> 💡 当前为 Mock 模式，请配置 LLM API Key 以生成真实智能总结。

**主题**
{user_inputs[0] if user_inputs else session['title']}

**说明**
- 请配置 `OPENAI_API_KEY` 后点击「重新生成」获取 AI 总结
"""

    context = "\n".join(user_inputs[-5:]) if user_inputs else session["title"]

    try:
        client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL)
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "你是一个专业的企业总结助手。请根据用户提供的信息生成一份结构化的智能总结，使用 Markdown 格式，包含核心议题、关键结论、待办事项、重点关注等部分。语言简洁，控制在500字以内。"},
                {"role": "user", "content": f"请基于以下信息生成总结：\n\n{context[:8000]}"}],
            temperature=0.3,
            max_tokens=1500)
        return resp.choices[0].message.content or "总结生成失败。"
    except Exception as e:
        return _fallback_summary([], session["title"], [], str(e))


@router.post("/sessions/{session_id}/messages")
async def send_message(session_id: str, body: SendMessageRequest, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="总结会话不存在")

    # 保存用户消息
    await SummaryStore.add_message(session_id, user_id, "user", body.content)

    # 如果是首次消息且来源为 free，且还没有总结内容，自动触发生成
    existing_msgs = await SummaryStore.get_messages(session_id)
    user_msgs = [m for m in existing_msgs if m["role"] == "user"]

    # 生成 AI 回复
    summary_content = session.get("summary_content", "")
    if summary_content:
        # 有总结内容时，基于总结进行追问
        ai_reply = await _call_llm_chat(session_id, body.content, summary_content)
    else:
        # 还没有总结，先引导生成
        ai_reply = await _call_llm_chat(session_id, body.content, "尚未生成总结，请先创建总结。")

    await SummaryStore.add_message(session_id, "system", "assistant", ai_reply)

    return {"ok": True, "reply": ai_reply}


@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str, user_id: str = Depends(get_current_user_id)):
    messages = await SummaryStore.get_messages(session_id)
    return {"messages": messages}


@router.post("/sessions/{session_id}/invite")
async def invite_users(session_id: str, body: InviteRequest, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="总结会话不存在")
    updated = await SummaryStore.invite(session_id, body.user_ids)
    messages = await SummaryStore.get_messages(session_id)
    updated["messages"] = messages
    return {"ok": True, "session": updated}


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, user_id: str = Depends(get_current_user_id)):
    session = await SummaryStore.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="总结会话不存在")
    if session.get("creator_id") != user_id:
        raise HTTPException(status_code=403, detail="只有创建者可以删除总结")
    await SummaryStore.delete(session_id)
    return {"ok": True}


@router.get("/sources")
async def get_available_sources(user_id: str = Depends(get_current_user_id)):
    """获取用户可用的总结来源（会话和群聊列表）"""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """SELECT c.id, c.type,
                          CASE WHEN c.type = 'group' THEN g.name
                               WHEN c.type = 'agent' THEN COALESCE(a.name, 'AI 助手')
                               ELSE COALESCE(u.nickname, '未知用户') END as name,
                          CASE WHEN c.type = 'group' THEN g.avatar_url
                               WHEN c.type = 'agent' THEN COALESCE(a.avatar_url, '')
                               ELSE COALESCE(u.avatar_url, '') END as avatar
                   FROM conversation_participants cp
                   JOIN conversations c ON cp.conversation_id = c.id
                   LEFT JOIN users u ON c.peer_user_id = u.id
                   LEFT JOIN groups g ON c.group_id = g.id
                   LEFT JOIN agents a ON c.agent_id = a.id
                   WHERE cp.user_id = ?
                   ORDER BY c.created_at DESC""",
                (user_id,))
            conversations = []
            for row in await cur.fetchall():
                r = dict(row)
                r["source_type"] = "group" if r.get("type") == "group" else "conversation"
                conversations.append(r)

            cur2 = await db.execute(
                """SELECT g.id, g.name, COALESCE(g.avatar_url, '') as avatar
                   FROM group_members gm
                   JOIN groups g ON gm.group_id = g.id
                   WHERE gm.user_id = ?
                   ORDER BY g.created_at DESC""",
                (user_id,))
            groups = []
            for row in await cur2.fetchall():
                r = dict(row)
                r["source_type"] = "group"
                groups.append(r)

        return {"conversations": conversations, "groups": groups}
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"加载来源失败: {e}", exc_info=True)
        return {"conversations": [], "groups": [], "error": str(e)}
