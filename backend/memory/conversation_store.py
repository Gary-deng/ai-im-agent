import json
import uuid

import aiosqlite

from .db import DB_PATH


class ConversationStore:
    @staticmethod
    async def add_message(
        session_id: str,
        role: str,
        content: str,
        conversation_id: str | None = None,
        sender_id: str | None = None,
        sender_type: str = "user",
        content_type: str = "text",
    ) -> str:
        msg_id = str(uuid.uuid4())
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO messages
                   (id, session_id, conversation_id, sender_id, sender_type,
                    role, content_type, content, payload)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    msg_id, session_id, conversation_id or session_id,
                    sender_id, sender_type, role, content_type, content,
                    json.dumps({"text": content}),
                ),
            )
            await db.commit()
        return msg_id

    @staticmethod
    async def get_recent(
        session_id: str,
        limit: int = 20,
        conversation_id: str | None = None,
    ) -> list[dict]:
        conv_id = conversation_id or session_id
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM messages
                   WHERE (session_id = ? OR conversation_id = ?)
                   ORDER BY created_at DESC LIMIT ?""",
                (session_id, conv_id, limit),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in reversed(rows)]

    @staticmethod
    async def get_by_conversation(
        conversation_id: str, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM messages
                   WHERE conversation_id = ?
                   ORDER BY created_at DESC LIMIT ? OFFSET ?""",
                (conversation_id, limit, offset),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in reversed(rows)]
