import aiosqlite
from fastapi import APIRouter

from ..models.message import FeedbackMessage
from ..memory.db import DB_PATH

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("/")
async def submit_feedback(payload: FeedbackMessage):
    if payload.feedback not in {"good", "bad", "retry"}:
        return {"ok": False, "error": "invalid feedback"}
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE turn_logs SET user_feedback = ? WHERE id = ?",
            (payload.feedback, payload.turn_id),
        )
        await db.commit()
    return {"ok": True}
