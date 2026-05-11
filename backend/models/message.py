from pydantic import BaseModel


class UserMessage(BaseModel):
    type: str = "user_message"
    session_id: str
    user_id: str
    text: str
    force_agent_loop: bool = False


class FeedbackMessage(BaseModel):
    turn_id: str
    feedback: str
    session_id: str | None = None
    user_id: str | None = None
