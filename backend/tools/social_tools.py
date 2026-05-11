"""社交发帖工具：发朋友圈、发广场（均需人工确认）。"""

import uuid
import json
import aiosqlite
from ..memory.db import DB_PATH


async def post_to_moments(content: str, user_id: str) -> dict:
    """
    将内容发布到朋友圈（Moments）。
    此工具标记为 require_approval，调用后会创建 pending action 等待用户确认。
    该函数在用户确认后由 pending_router 直接调用。
    """
    post_id = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO moments(id, author_id, content, media_urls, source) VALUES(?,?,?,?,?)",
            (post_id, user_id, content, json.dumps([]), "agent"),
        )
        await db.commit()
    return {"success": True, "post_id": post_id, "platform": "moments", "content": content}


async def post_to_plaza(title: str, content: str, category: str, user_id: str) -> dict:
    """
    将内容发布到广场（Plaza）。
    此工具标记为 require_approval，调用后会创建 pending action 等待用户确认。
    该函数在用户确认后由 pending_router 直接调用。
    """
    post_id = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO plaza_posts(id, author_id, title, content, category, source) VALUES(?,?,?,?,?,?)",
            (post_id, user_id, title or content[:30], content, category or "其他", "agent"),
        )
        await db.commit()
    return {"success": True, "post_id": post_id, "platform": "plaza", "title": title, "content": content}


async def send_summary_to_group(group_id: str, summary: str, user_id: str) -> dict:
    """
    将总结内容发送到指定群聊。
    此工具标记为 require_approval，调用后会创建 pending action 等待用户确认。
    该函数在用户确认后由 pending_router 直接调用。
    """
    import aiosqlite as _aio
    msg_id = str(uuid.uuid4())
    async with _aio.connect(DB_PATH) as db:
        # 找到群对应的 conversation_id
        cur = await db.execute(
            "SELECT id FROM conversations WHERE group_id=? LIMIT 1", (group_id,)
        )
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "找不到群聊会话"}
        conv_id = row[0]
        await db.execute(
            "INSERT INTO messages(id,conversation_id,sender_id,sender_type,role,content_type,content) VALUES(?,?,?,?,?,?,?)",
            (msg_id, conv_id, user_id, "agent", "assistant", "text", f"📋 **群聊总结**\n\n{summary}"),
        )
        await db.commit()
    return {"success": True, "message_id": msg_id, "group_id": group_id}
