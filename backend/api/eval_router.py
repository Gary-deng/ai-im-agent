from typing import Optional
import aiosqlite
from fastapi import APIRouter, Query

from ..memory.db import DB_PATH

router = APIRouter(prefix="/eval", tags=["eval"])


@router.get("/stats")
async def eval_stats():
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT route, COUNT(*) FROM turn_logs GROUP BY route
            """
        )
        rows = await cur.fetchall()
        cur2 = await db.execute(
            """
            SELECT user_feedback, COUNT(*) FROM turn_logs
            WHERE user_feedback IS NOT NULL
            GROUP BY user_feedback
            """
        )
        fb_rows = await cur2.fetchall()
        cur3 = await db.execute(
            """
            SELECT route, total_latency_ms FROM turn_logs
            WHERE total_latency_ms IS NOT NULL
            ORDER BY total_latency_ms
            """
        )
        lat_rows = await cur3.fetchall()
        cur4 = await db.execute(
            """
            SELECT intent, user_feedback, COUNT(*)
            FROM turn_logs
            WHERE user_feedback IS NOT NULL AND intent IS NOT NULL
            GROUP BY intent, user_feedback
            """
        )
        intent_fb_rows = await cur4.fetchall()

    def percentiles(values: list[float]) -> dict:
        if not values:
            return {"p50": 0, "p95": 0, "p99": 0}
        idx = lambda p: min(len(values) - 1, int((len(values) - 1) * p))
        return {
            "p50": round(values[idx(0.5)], 2),
            "p95": round(values[idx(0.95)], 2),
            "p99": round(values[idx(0.99)], 2),
        }

    fast_values = [r[1] for r in lat_rows if r[0] == "fast_path"]
    agent_values = [r[1] for r in lat_rows if r[0] == "agent_loop"]

    by_intent: dict[str, dict[str, int]] = {}
    for intent, feedback, count in intent_fb_rows:
        by_intent.setdefault(intent, {"good": 0, "bad": 0, "retry": 0})
        by_intent[intent][feedback] = count

    return {
        "route_distribution": {k: v for k, v in rows},
        "feedback_stats": {
            "overall": {k: v for k, v in fb_rows},
            "by_intent": by_intent,
        },
        "latency_by_route": {
            "fast_path": percentiles(fast_values),
            "agent_loop": percentiles(agent_values),
        },
    }


@router.get("/logs")
async def eval_logs(limit: int = 50, agent_id: Optional[str] = Query(None)):
    async with aiosqlite.connect(DB_PATH) as db:
        if agent_id:
            cur = await db.execute(
                """
                SELECT id, session_id, route, intent, classifier_confidence,
                       total_latency_ms, user_feedback, created_at, user_message, agent_reply, tools_called
                FROM agent_invocation_logs
                WHERE agent_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (agent_id, limit),
            )
        else:
            cur = await db.execute(
                """
                SELECT id, session_id, route, intent, classifier_confidence,
                       total_latency_ms, user_feedback, created_at, user_message, NULL as agent_reply, tools_called
                FROM turn_logs
                ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            )
        rows = await cur.fetchall()
    return [
        {
            "id": r[0],
            "session_id": r[1],
            "route": r[2],
            "intent": r[3],
            "classifier_confidence": r[4],
            "total_latency_ms": r[5],
            "user_feedback": r[6],
            "created_at": r[7],
            "user_message": r[8],
            "agent_reply": r[9],
            "tools_called": r[10],
        }
        for r in rows
    ]


@router.get("/agent-stats/{agent_id}")
async def agent_stats(agent_id: str):
    """某 Agent 的调用统计面板数据。"""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*), AVG(total_latency_ms) FROM agent_invocation_logs WHERE agent_id=?",
            (agent_id,),
        )
        total_row = await cur.fetchone()
        cur = await db.execute(
            "SELECT user_feedback, COUNT(*) FROM agent_invocation_logs WHERE agent_id=? AND user_feedback IS NOT NULL GROUP BY user_feedback",
            (agent_id,),
        )
        fb_rows = await cur.fetchall()
        cur = await db.execute(
            "SELECT DATE(created_at), COUNT(*) FROM agent_invocation_logs WHERE agent_id=? GROUP BY DATE(created_at) ORDER BY DATE(created_at) DESC LIMIT 7",
            (agent_id,),
        )
        daily_rows = await cur.fetchall()
    return {
        "total_calls": total_row[0] if total_row else 0,
        "avg_latency_ms": round(total_row[1] or 0, 2),
        "feedback": {k: v for k, v in fb_rows},
        "daily_calls": [{"date": r[0], "count": r[1]} for r in daily_rows],
    }
