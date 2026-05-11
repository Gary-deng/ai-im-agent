from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr

from ..auth.jwt_handler import create_access_token
from ..memory.user_store import UserStore

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    nickname: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest):
    existing = await UserStore.get_by_email(body.email)
    if existing:
        raise HTTPException(status_code=400, detail="该邮箱已被注册")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少 6 位")
    user = await UserStore.create(body.email, body.nickname, body.password)
    token = create_access_token(user["id"], {"nickname": user["nickname"]})
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login")
async def login(body: LoginRequest):
    user = await UserStore.get_by_email(body.email)
    if not user or not UserStore.verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")
    token = create_access_token(user["id"], {"nickname": user["nickname"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "email": user["email"],
            "nickname": user["nickname"],
            "avatar_url": user.get("avatar_url", ""),
        },
    }


@router.get("/me")
async def me_route(user_id: str = None):
    # 通过 dependency 注入在 main 中处理
    pass
