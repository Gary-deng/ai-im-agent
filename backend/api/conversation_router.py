"""会话管理路由：私聊会话 CRUD + 消息列表。"""

import uuid
from typing import Optional

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH

router = APIRouter(prefix="/conversations", tags=["conversations"])


# ── 获取当前用户的所有会话（含最后一条消息+未读数）─────────────────────────────
@router.get("")
async def list_conversations(user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT c.id, c.type, c.peer_user_id, c.group_id, c.agent_id, c.owner_id, c.created_at,
                   (SELECT content FROM messages WHERE conversation_id=c.id ORDER BY created_at DESC LIMIT 1) as last_msg,
                   (SELECT created_at FROM messages WHERE conversation_id=c.id ORDER BY created_at DESC LIMIT 1) as last_msg_at,
                   (SELECT COUNT(*) FROM messages WHERE conversation_id=c.id AND created_at > COALESCE(
                       (SELECT last_read_at FROM conversation_participants WHERE conversation_id=c.id AND user_id=?), '1970-01-01')
                   ) as unread_count
            FROM conversations c
            JOIN conversation_participants cp ON cp.conversation_id=c.id AND cp.user_id=?
            ORDER BY last_msg_at DESC NULLS LAST
            """,
            (user_id, user_id),
        )
        rows = await cur.fetchall()
    result = []
    for r in rows:
        item = dict(r)
        # 如果是私聊，附上对方用户信息
        if item["type"] == "private" and item["peer_user_id"]:
            async with aiosqlite.connect(DB_PATH) as db2:
                db2.row_factory = aiosqlite.Row
                cur2 = await db2.execute(
                    "SELECT id, nickname, avatar_url FROM users WHERE id=?",
                    (item["peer_user_id"],),
                )
                peer = await cur2.fetchone()
                if peer:
                    item["peer_user"] = dict(peer)
        elif item["type"] == "agent" and item["agent_id"]:
            async with aiosqlite.connect(DB_PATH) as db2:
                db2.row_factory = aiosqlite.Row
                cur2 = await db2.execute(
                    "SELECT id, name, avatar_url FROM agents WHERE id=?",
                    (item["agent_id"],),
                )
                ag = await cur2.fetchone()
                if ag:
                    item["agent_info"] = dict(ag)
        elif item["type"] == "group" and item["group_id"]:
            async with aiosqlite.connect(DB_PATH) as db2:
                db2.row_factory = aiosqlite.Row
                cur2 = await db2.execute(
                    "SELECT id, name, avatar_url FROM groups WHERE id=?",
                    (item["group_id"],),
                )
                grp = await cur2.fetchone()
                if grp:
                    item["group_info"] = dict(grp)
        result.append(item)
    return result


class PrivateChatRequest(BaseModel):
    peer_user_id: str


@router.post("/private", status_code=status.HTTP_201_CREATED)
async def get_or_create_private(
    body: PrivateChatRequest,
    user_id: str = Depends(get_current_user_id),
):
    """获取或创建与指定用户的私聊会话。"""
    if body.peer_user_id == user_id:
        raise HTTPException(status_code=400, detail="不能和自己私聊")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        # 检查是否已存在
        cur = await db.execute(
            """
            SELECT c.id FROM conversations c
            JOIN conversation_participants cp1 ON cp1.conversation_id=c.id AND cp1.user_id=?
            JOIN conversation_participants cp2 ON cp2.conversation_id=c.id AND cp2.user_id=?
            WHERE c.type='private'
            LIMIT 1
            """,
            (user_id, body.peer_user_id),
        )
        existing = await cur.fetchone()
        if existing:
            cur2 = await db.execute(
                "SELECT id, type, peer_user_id, agent_id, group_id, owner_id, created_at FROM conversations WHERE id=?",
                (existing["id"],),
            )
            row = await cur2.fetchone()
            return dict(row)

        # 新建
        conv_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO conversations(id, type, peer_user_id, owner_id) VALUES(?,?,?,?)",
            (conv_id, "private", body.peer_user_id, user_id),
        )
        await db.execute(
            "INSERT INTO conversation_participants(conversation_id, user_id) VALUES(?,?),(?,?)",
            (conv_id, user_id, conv_id, body.peer_user_id),
        )
        await db.commit()
        return {
            "id": conv_id, "type": "private",
            "peer_user_id": body.peer_user_id,
            "owner_id": user_id,
            "created_at": None,
        }


class AgentChatRequest(BaseModel):
    agent_id: str


@router.post("/agent", status_code=status.HTTP_201_CREATED)
async def get_or_create_agent_chat(
    body: AgentChatRequest,
    user_id: str = Depends(get_current_user_id),
):
    """获取或创建与指定 Agent 的私聊会话。"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id FROM conversations WHERE type='agent' AND agent_id=? AND owner_id=? LIMIT 1",
            (body.agent_id, user_id),
        )
        existing = await cur.fetchone()
        if existing:
            cur2 = await db.execute(
                "SELECT id, type, peer_user_id, agent_id, group_id, owner_id, created_at FROM conversations WHERE id=?",
                (existing["id"],),
            )
            row = await cur2.fetchone()
            return dict(row)

        conv_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO conversations(id, type, agent_id, owner_id) VALUES(?,?,?,?)",
            (conv_id, "agent", body.agent_id, user_id),
        )
        await db.execute(
            "INSERT INTO conversation_participants(conversation_id, user_id) VALUES(?,?)",
            (conv_id, user_id),
        )
        await db.commit()
        return {
            "id": conv_id, "type": "agent",
            "agent_id": body.agent_id,
            "owner_id": user_id,
            "created_at": None,
        }


@router.get("/{conv_id}/messages")
async def list_messages(
    conv_id: str,
    limit: int = Query(50, le=200),
    before: Optional[str] = Query(None),
    user_id: str = Depends(get_current_user_id),
):
    """获取会话消息（支持游标分页）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if before:
            cur = await db.execute(
                """SELECT m.id, m.conversation_id, m.sender_id, m.sender_type, m.role,
                          m.content_type, m.content, m.payload, m.created_at,
                          COALESCE(u.nickname, m.sender_id) AS sender_name
                   FROM messages m
                   LEFT JOIN users u ON u.id = m.sender_id
                   WHERE m.conversation_id=? AND m.created_at < ?
                   ORDER BY m.created_at DESC LIMIT ?""",
                (conv_id, before, limit),
            )
        else:
            cur = await db.execute(
                """SELECT m.id, m.conversation_id, m.sender_id, m.sender_type, m.role,
                          m.content_type, m.content, m.payload, m.created_at,
                          COALESCE(u.nickname, m.sender_id) AS sender_name
                   FROM messages m
                   LEFT JOIN users u ON u.id = m.sender_id
                   WHERE m.conversation_id=?
                   ORDER BY m.created_at DESC LIMIT ?""",
                (conv_id, limit),
            )
        rows = await cur.fetchall()
        # 更新已读时间
        await db.execute(
            "UPDATE conversation_participants SET last_read_at=CURRENT_TIMESTAMP WHERE conversation_id=? AND user_id=?",
            (conv_id, user_id),
        )
        await db.commit()
    return list(reversed([dict(r) for r in rows]))


class SendMessageRequest(BaseModel):
    content: str
    content_type: str = "text"
    payload: Optional[dict] = None


@router.post("/{conv_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    conv_id: str,
    body: SendMessageRequest,
    user_id: str = Depends(get_current_user_id),
):
    """用户发送消息到会话（非 Agent 对话走此接口，Agent 对话由 WebSocket 驱动）。"""
    import json
    msg_id = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO messages(id,conversation_id,sender_id,sender_type,role,content_type,content,payload) VALUES(?,?,?,?,?,?,?,?)",
            (msg_id, conv_id, user_id, "user", "user", body.content_type, body.content,
             json.dumps(body.payload or {})),
        )
        await db.commit()
    return {"id": msg_id, "conversation_id": conv_id, "content": body.content, "content_type": body.content_type}


@router.post("/{conv_id}/summarize")
async def summarize_conversation(
    conv_id: str,
    user_id: str = Depends(get_current_user_id),
):
    """对私聊/Agent 会话做智能总结。"""
    import os, json as _json
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """SELECT m.role, m.content, COALESCE(u.nickname, m.sender_id) AS sender_name
               FROM messages m LEFT JOIN users u ON u.id = m.sender_id
               WHERE m.conversation_id=? ORDER BY m.created_at ASC LIMIT 80""",
            (conv_id,),
        )
        rows = await cur.fetchall()

    if not rows:
        return {"summary": "（暂无消息记录）"}

    lines = []
    for r in rows:
        name = r["sender_name"] or (r["role"] if r["role"] else "未知")
        lines.append(f"{name}: {r['content']}")
    chat_text = "\n".join(lines)

    api_key = os.getenv("OPENAI_API_KEY", "")
    if api_key:
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            )
            model = os.getenv("OPENAI_MODEL", "deepseek-v4-flash")
            resp = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是一个对话总结助手。请对以下对话进行简洁的结构化总结，包括：主要话题、关键信息、待办事项（如有）。用中文输出，不超过300字。"},
                    {"role": "user", "content": f"对话内容：\n{chat_text}"},
                ],
                max_tokens=500,
                temperature=0.3,
            )
            summary = resp.choices[0].message.content or "（总结为空）"
        except Exception as e:
            summary = f"（总结服务异常：{e}）"
    else:
        # Mock 模式
        topic_count = len(set(r["content"][:10] for r in rows))
        summary = (
            f"**对话总结（Mock 模式）**\n\n"
            f"• 本次对话共 {len(rows)} 条消息\n"
            f"• 涉及约 {topic_count} 个话题\n"
            f"• 主要内容：{rows[0]['content'][:50]}…\n\n"
            f"（配置真实 API Key 后可获得准确总结）"
        )

    return {"summary": summary}
