from fastapi import APIRouter, Depends, HTTPException

from ..auth.dependencies import get_current_user_id
from ..memory.user_store import UserStore

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_me(user_id: str = Depends(get_current_user_id)):
    user = await UserStore.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return {
        "id": user["id"],
        "email": user["email"],
        "nickname": user["nickname"],
        "avatar_url": user.get("avatar_url", ""),
        "bio": user.get("bio", ""),
    }


@router.get("")
async def list_users(user_id: str = Depends(get_current_user_id)):
    """列出所有用户（联系人列表用）。"""
    users = await UserStore.list_all()
    return [
        {"id": u["id"], "email": u["email"], "nickname": u["nickname"], "avatar_url": u.get("avatar_url", "")}
        for u in users
        if u["id"] != user_id
    ]
