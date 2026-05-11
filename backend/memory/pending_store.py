import json
import uuid
from datetime import datetime, timedelta, timezone

import aiosqlite

from .db import DB_PATH


class PendingStore:
    @staticmethod
    async def enqueue(
        agent_id: str,
        action_type: str,
        payload: dict,
        invocation_id: str | None = None,
        expires_in_seconds: int = 86400,
    ) -> str:
        action_id = str(uuid.uuid4())
        expires_at = (datetime.now(timezone.utc) + timedelta(seconds=expires_in_seconds)).isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO agent_pending_actions
                   (id, agent_id, invocation_id, action_type, payload, status, expires_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (
                    action_id, agent_id, invocation_id,
                    action_type,
                    json.dumps(payload, ensure_ascii=False),
                    "pending",
                    expires_at,
                ),
            )
            await db.commit()
        return action_id

    @staticmethod
    async def list_pending(agent_id: str) -> list[dict]:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM agent_pending_actions
                   WHERE agent_id = ? AND status = 'pending' AND expires_at > ?
                   ORDER BY created_at DESC""",
                (agent_id, now),
            ) as cur:
                rows = await cur.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["payload"] = json.loads(d.get("payload") or "{}")
            result.append(d)
        return result

    @staticmethod
    async def review(
        action_id: str,
        decision: str,         # approved | rejected
        reviewed_by: str,
        review_note: str = "",
    ) -> dict | None:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """UPDATE agent_pending_actions
                   SET status = ?, reviewed_by = ?, reviewed_at = ?, review_note = ?
                   WHERE id = ?""",
                (decision, reviewed_by, now, review_note, action_id),
            )
            await db.commit()
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM agent_pending_actions WHERE id = ?", (action_id,)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.get("payload") or "{}")
        return d

    @staticmethod
    async def get(action_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM agent_pending_actions WHERE id=?", (action_id,)
            )
            row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.get("payload") or "{}")
        return d

    @staticmethod
    async def expire_overdue() -> int:
        """将已过期但仍 pending 的任务标记为 expired，返回影响行数。"""
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "UPDATE agent_pending_actions SET status = 'expired' WHERE status = 'pending' AND expires_at <= ?",
                (now,),
            )
            await db.commit()
            return cur.rowcount
