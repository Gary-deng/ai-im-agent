import json
import uuid
import aiosqlite
from .db import DB_PATH


class SummaryStore:
    @staticmethod
    async def create(creator_id: str, title: str, source_type: str = "free",
                     source_ids: list[str] | None = None,
                     source_names: list[str] | None = None) -> dict:
        sid = uuid.uuid4().hex[:12]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO summary_sessions (id, creator_id, title, source_type, source_ids, source_names, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                (sid, creator_id, title, source_type,
                 json.dumps(source_ids or [], ensure_ascii=False),
                 json.dumps(source_names or [], ensure_ascii=False)))
            await db.execute(
                "INSERT OR IGNORE INTO summary_participants (session_id, user_id, role) VALUES (?, ?, 'creator')",
                (sid, creator_id))
            await db.commit()
        return await SummaryStore.get(sid)

    @staticmethod
    async def get(session_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM summary_sessions WHERE id = ?", (session_id,))
            row = await cur.fetchone()
            if not row:
                return None
            s = dict(row)
            s["source_ids"] = json.loads(s.get("source_ids", "[]"))
            s["source_names"] = json.loads(s.get("source_names", "[]"))
            s["participants"] = await SummaryStore._get_participants(db, session_id)
            return s

    @staticmethod
    async def list_by_user(user_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                """SELECT s.* FROM summary_sessions s
                   INNER JOIN summary_participants sp ON s.id = sp.session_id
                   WHERE sp.user_id = ?
                   ORDER BY s.updated_at DESC""",
                (user_id,))
            rows = await cur.fetchall()
            result = []
            for row in rows:
                s = dict(row)
                s["source_ids"] = json.loads(s.get("source_ids", "[]"))
                s["source_names"] = json.loads(s.get("source_names", "[]"))
                s["participants"] = await SummaryStore._get_participants(db, s["id"])
                result.append(s)
            return result

    @staticmethod
    async def update(session_id: str, **kwargs) -> dict | None:
        allowed = {"title", "source_type", "source_ids", "source_names", "status", "summary_content"}
        updates = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        if not updates:
            return await SummaryStore.get(session_id)
        if "source_ids" in updates:
            updates["source_ids"] = json.dumps(updates["source_ids"], ensure_ascii=False)
        if "source_names" in updates:
            updates["source_names"] = json.dumps(updates["source_names"], ensure_ascii=False)
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values())
        set_clause += ", updated_at = CURRENT_TIMESTAMP"
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                f"UPDATE summary_sessions SET {set_clause} WHERE id = ?",
                (*values, session_id))
            await db.commit()
        return await SummaryStore.get(session_id)

    @staticmethod
    async def delete(session_id: str) -> bool:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM summary_messages WHERE session_id = ?", (session_id,))
            await db.execute("DELETE FROM summary_participants WHERE session_id = ?", (session_id,))
            await db.execute("DELETE FROM summary_sessions WHERE id = ?", (session_id,))
            await db.commit()
        return True

    @staticmethod
    async def invite(session_id: str, user_ids: list[str]) -> dict:
        async with aiosqlite.connect(DB_PATH) as db:
            for uid in user_ids:
                await db.execute(
                    "INSERT OR IGNORE INTO summary_participants (session_id, user_id, role) VALUES (?, ?, 'participant')",
                    (session_id, uid))
            await db.commit()
        return await SummaryStore.get(session_id)

    @staticmethod
    async def add_message(session_id: str, user_id: str, role: str, content: str) -> dict:
        mid = uuid.uuid4().hex[:12]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO summary_messages (id, session_id, user_id, role, content) VALUES (?, ?, ?, ?, ?)",
                (mid, session_id, user_id, role, content))
            await db.execute(
                "UPDATE summary_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (session_id,))
            await db.commit()
        return {"id": mid, "session_id": session_id, "user_id": user_id, "role": role, "content": content}

    @staticmethod
    async def get_messages(session_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM summary_messages WHERE session_id = ? ORDER BY created_at ASC",
                (session_id,))
            return [dict(row) for row in await cur.fetchall()]

    @staticmethod
    async def _get_participants(db, session_id: str) -> list[dict]:
        cur = await db.execute(
            """SELECT sp.user_id, sp.role, sp.joined_at, u.nickname, u.avatar_url
               FROM summary_participants sp
               LEFT JOIN users u ON sp.user_id = u.id
               WHERE sp.session_id = ?""",
            (session_id,))
        return [{"user_id": r[0], "role": r[1], "joined_at": r[2], "nickname": r[3], "avatar_url": r[4]}
                for r in await cur.fetchall()]
