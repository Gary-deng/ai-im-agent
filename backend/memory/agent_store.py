import json
import uuid
from datetime import datetime, timezone

import aiosqlite

from .db import DB_PATH


class AgentStore:
    @staticmethod
    async def create(owner_id: str, data: dict) -> dict:
        agent_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO agents
                   (id, owner_id, name, avatar_url, description, welcome_message,
                    system_prompt, model_id, temperature, max_tokens,
                    tools_config, kb_ids, kb_top_k, kb_must_cite,
                    web_search_enabled, web_search_quota, daily_quota,
                    visibility, status, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    agent_id, owner_id,
                    data.get("name", "未命名 Agent"),
                    data.get("avatar_url", ""),
                    data.get("description", ""),
                    data.get("welcome_message", "你好！我是你的 AI 助手，有什么可以帮你的？"),
                    data.get("system_prompt", ""),
                    data.get("model_id", "deepseek-v4-flash"),
                    data.get("temperature", 0.20),
                    data.get("max_tokens", 4000),
                    json.dumps(data.get("tools_config", {}), ensure_ascii=False),
                    json.dumps(data.get("kb_ids", []), ensure_ascii=False),
                    data.get("kb_top_k", 3),
                    1 if data.get("kb_must_cite") else 0,
                    1 if data.get("web_search_enabled") else 0,
                    data.get("web_search_quota", 20),
                    data.get("daily_quota", data.get("daily_call_budget", 200)),
                    data.get("visibility", "private"),
                    "active",
                    now, now,
                ),
            )
            await db.commit()
        return await AgentStore.get(agent_id)

    @staticmethod
    async def get(agent_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)) as cur:
                row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["tools_config"] = json.loads(d.get("tools_config") or "{}")
        d["kb_ids"] = json.loads(d.get("kb_ids") or "[]")
        d["kb_must_cite"] = bool(d.get("kb_must_cite"))
        d["web_search_enabled"] = bool(d.get("web_search_enabled"))
        return d

    @staticmethod
    async def list_by_owner(owner_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM agents WHERE owner_id = ? AND status != 'deleted' ORDER BY created_at DESC",
                (owner_id,),
            ) as cur:
                rows = await cur.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["tools_config"] = json.loads(d.get("tools_config") or "{}")
            d["kb_ids"] = json.loads(d.get("kb_ids") or "[]")
            d["kb_must_cite"] = bool(d.get("kb_must_cite"))
            d["web_search_enabled"] = bool(d.get("web_search_enabled"))
            result.append(d)
        return result

    @staticmethod
    async def update(agent_id: str, data: dict) -> dict | None:
        now = datetime.now(timezone.utc).isoformat()
        fields, values = [], []
        for key in (
            "name", "avatar_url", "description", "welcome_message",
            "system_prompt", "model_id", "temperature", "max_tokens",
            "kb_top_k", "web_search_quota", "daily_quota", "visibility",
        ):
            if key in data:
                fields.append(f"{key} = ?")
                values.append(data[key])
        for json_key in ("tools_config", "kb_ids"):
            if json_key in data:
                fields.append(f"{json_key} = ?")
                values.append(json.dumps(data[json_key], ensure_ascii=False))
        for bool_key in ("kb_must_cite", "web_search_enabled"):
            if bool_key in data:
                fields.append(f"{bool_key} = ?")
                values.append(1 if data[bool_key] else 0)
        if not fields:
            return await AgentStore.get(agent_id)
        fields.append("updated_at = ?")
        values.extend([now, agent_id])
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                f"UPDATE agents SET {', '.join(fields)} WHERE id = ?", values
            )
            await db.commit()
        return await AgentStore.get(agent_id)

    @staticmethod
    async def set_status(agent_id: str, status: str) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE agents SET status = ?, updated_at = ? WHERE id = ?",
                (status, datetime.now(timezone.utc).isoformat(), agent_id),
            )
            await db.commit()

    @staticmethod
    async def get_stats(agent_id: str) -> dict:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT
                     COUNT(*) as total_calls,
                     AVG(total_latency_ms) as avg_latency,
                     SUM(CASE WHEN user_feedback='good' THEN 1 ELSE 0 END) as good,
                     SUM(CASE WHEN user_feedback='bad' THEN 1 ELSE 0 END) as bad
                   FROM agent_invocation_logs WHERE agent_id = ?""",
                (agent_id,),
            ) as cur:
                row = await cur.fetchone()
        d = dict(row) if row else {}
        return {
            "total_calls": d.get("total_calls") or 0,
            "avg_latency_ms": round(d.get("avg_latency") or 0, 1),
            "feedback": {"good": d.get("good") or 0, "bad": d.get("bad") or 0},
        }
