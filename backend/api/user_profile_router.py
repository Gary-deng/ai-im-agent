"""用户资料编辑路由。"""

import aiosqlite
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH

router = APIRouter(prefix="/profile", tags=["profile"])


class ProfileUpdateRequest(BaseModel):
    nickname: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None


@router.get("")
async def get_my_profile(user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, email, nickname, avatar_url, bio, created_at FROM users WHERE id=?",
            (user_id,),
        )
        row = await cur.fetchone()
    return dict(row) if row else {}


@router.patch("")
async def update_my_profile(body: ProfileUpdateRequest, user_id: str = Depends(get_current_user_id)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return {"ok": True}
    set_clause = ", ".join(f"{k}=?" for k in updates)
    values = list(updates.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {set_clause} WHERE id=?", values)
        await db.commit()
    return {"ok": True, **updates}
