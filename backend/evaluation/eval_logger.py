import json
import uuid

import aiosqlite

from ..memory.db import DB_PATH


class EvalLogger:
    async def log_turn(
        self,
        session_id: str,
        user_message: str,
        route: str,
        intent: str | None,
        classifier_confidence: float | None,
        tools_called: list[str],
        total_latency_ms: float,
        route_latency_ms: float,
        complexity_reason: str | None = None,
        is_success: bool = True,
        error: str | None = None,
        agent_id: str | None = None,
        conversation_id: str | None = None,
    ) -> str:
        turn_id = str(uuid.uuid4())
        async with aiosqlite.connect(DB_PATH) as db:
            # V4 turn_logs（保留兼容）
            await db.execute(
                """INSERT INTO turn_logs
                   (id, session_id, user_message, route, intent, complexity_reason,
                    classifier_confidence, route_latency_ms, total_latency_ms,
                    tools_called, is_success, error)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    turn_id, session_id, user_message, route, intent, complexity_reason,
                    classifier_confidence, route_latency_ms, total_latency_ms,
                    json.dumps(tools_called, ensure_ascii=False),
                    1 if is_success else 0, error,
                ),
            )
            # V5.1 agent_invocation_logs
            await db.execute(
                """INSERT INTO agent_invocation_logs
                   (id, agent_id, conversation_id, user_id, session_id,
                    route, intent, classifier_confidence,
                    user_message, tools_called, total_latency_ms)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    turn_id, agent_id, conversation_id or session_id, "system", session_id,
                    route, intent, classifier_confidence,
                    user_message,
                    json.dumps(tools_called, ensure_ascii=False),
                    total_latency_ms,
                ),
            )
            await db.commit()
        return turn_id

    async def update_feedback(self, turn_id: str, feedback: str) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE turn_logs SET user_feedback = ? WHERE id = ?", (feedback, turn_id)
            )
            await db.execute(
                "UPDATE agent_invocation_logs SET user_feedback = ? WHERE id = ?",
                (feedback, turn_id),
            )
            await db.commit()
