import uuid

from fastapi import APIRouter

from ..memory.session_store import SessionStore

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/session")
async def create_session(user_id: str):
    session_id = str(uuid.uuid4())
    await SessionStore.ensure(session_id, user_id)
    return {"session_id": session_id, "user_id": user_id}
