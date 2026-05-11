import uuid

import aiosqlite

from ..memory.db import DB_PATH
from ..memory.session_store import SessionStore


async def escalate_to_human(session_id: str, user_id: str, reason: str) -> dict:
    ticket_id = f"TK-{uuid.uuid4().hex[:8].upper()}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO escalation_log(id, session_id, user_id, reason, ticket_id)
            VALUES(?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), session_id, user_id, reason, ticket_id),
        )
        await db.commit()
    await SessionStore.set_escalated(session_id, True)
    return {"ticket_id": ticket_id}
