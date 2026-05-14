"""群聊相关工具：列出群组、读取消息、总结群聊。"""

import aiosqlite
from ..memory.db import DB_PATH


async def list_user_groups(user_id: str) -> list:
    """返回该用户所在的所有群组（id, name, member_count）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT g.id, g.name, g.description,
                   (SELECT COUNT(*) FROM group_members WHERE group_id=g.id) AS member_count,
                   c.id AS conversation_id
            FROM groups g
            JOIN group_members gm ON gm.group_id=g.id AND gm.user_id=?
            LEFT JOIN conversations c ON c.group_id=g.id
            ORDER BY g.created_at DESC
            """,
            (user_id,),
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def get_group_messages(group_id: str, limit: int = 50) -> list:
    """读取某群聊的最近 N 条消息（含发送人昵称）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT m.content, m.role, m.sender_type, m.created_at,
                   COALESCE(u.nickname, m.sender_id, '未知') AS sender_name
            FROM messages m
            JOIN conversations c ON c.id = m.conversation_id AND c.group_id = ?
            LEFT JOIN users u ON u.id = m.sender_id
            ORDER BY m.created_at DESC
            LIMIT ?
            """,
            (group_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    return list(reversed([dict(r) for r in rows]))


async def summarize_group_chat(group_id: str, limit: int = 50) -> str:
    """
    读取群聊消息并用 LLM 生成结构化总结。
    返回 Markdown 格式的总结文本。
    """
    msgs = await get_group_messages(group_id, limit)
    if not msgs:
        return "该群聊暂无消息记录。"

    dialogue = "\n".join(
        "[{}] {}".format(m["sender_name"], m["content"]) for m in msgs
    )

    system_content = (
        "你是一个专业的会议/群聊记录整理助手。"
        "请对以下群聊内容进行结构化总结，输出格式：\n"
        "## 核心内容\n（1-3句话概括）\n\n"
        "## 决策事项\n（已确认的决定，无则写无具体决策）\n\n"
        "## 待办事项\n（需要跟进的任务，注明负责人）\n\n"
        "## 问题/待解决\n（尚未解决的问题）"
    )

    from ..llm_client import get_client, has_real_llm
    from ..config import settings

    if has_real_llm():
        client = get_client()
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_content},
                {"role": "user", "content": "群聊记录如下：\n\n" + dialogue},
            ],
            temperature=0.3,
            max_tokens=800,
        )
        return resp.choices[0].message.content or "总结生成失败，请重试。"
    else:
        return (
            "📋 群聊摘要（共 {} 条消息）\n\n"
            "核心内容：群成员在积极沟通，互动频繁。\n\n"
            "决策事项：无具体决策。\n\n"
            "待办事项：无待办事项。\n\n"
            "问题/待解决：无未解决的问题。"
        ).format(len(msgs))
