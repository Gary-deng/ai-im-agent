import uuid

import aiosqlite

from .db import DB_PATH


class SessionStore:
    @staticmethod
    async def ensure(session_id: str, user_id: str) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT id FROM sessions WHERE id = ?", (session_id,))
            exists = await cur.fetchone()
            if not exists:
                await db.execute(
                    "INSERT INTO sessions(id, user_id) VALUES(?, ?)",
                    (session_id or str(uuid.uuid4()), user_id),
                )
                await db.commit()

    @staticmethod
    async def get(session_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT id, user_id, is_escalated, is_complex_session FROM sessions WHERE id = ?",
                (session_id,),
            )
            row = await cur.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "user_id": row[1],
            "is_escalated": bool(row[2]),
            "is_complex_session": bool(row[3]),
        }

    @staticmethod
    async def set_escalated(session_id: str, is_escalated: bool) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE sessions SET is_escalated = ? WHERE id = ?",
                (1 if is_escalated else 0, session_id),
            )
            await db.commit()

    @staticmethod
    async def set_complex(session_id: str, is_complex: bool) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE sessions SET is_complex_session = ? WHERE id = ?",
                (1 if is_complex else 0, session_id),
            )
            await db.commit()
