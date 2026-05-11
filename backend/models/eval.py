from pydantic import BaseModel


class TurnLog(BaseModel):
    id: str
    session_id: str
    route: str
    intent: str | None = None
    classifier_confidence: float | None = None
    total_latency_ms: float
    user_feedback: str | None = None
