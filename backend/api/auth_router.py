from fastapi import APIRouter, HTTPException, status, Request
from pydantic import BaseModel, EmailStr, field_validator
import re

from ..auth.jwt_handler import create_access_token
from ..memory.user_store import UserStore
from ..middleware.rate_limit import rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    nickname: str
    password: str

    @field_validator('password')
    @classmethod
    def validate_password_strength(cls, v):
        """验证密码强度：至少8位，包含大小写和数字"""
        if len(v) < 8:
            raise ValueError('密码至少需要8个字符')
        if not re.search(r'[A-Z]', v):
            raise ValueError('密码必须包含至少一个大写字母')
        if not re.search(r'[a-z]', v):
            raise ValueError('密码必须包含至少一个小写字母')
        if not re.search(r'\d', v):
            raise ValueError('密码必须包含至少一个数字')
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
@rate_limit(limit=10, window_seconds=3600, key_func=lambda req: req.client.host if req.client else "unknown")
async def register(request: Request, body: RegisterRequest):
    """用户注册端点，包含密码强度验证"""
    existing = await UserStore.get_by_email(body.email)
    if existing:
        raise HTTPException(status_code=400, detail="该邮箱已被注册")
    # 密码强度验证由Pydantic模型的field_validator自动执行
    user = await UserStore.create(body.email, body.nickname, body.password)
    token = create_access_token(user["id"], {"nickname": user["nickname"]})
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login")
@rate_limit(limit=5, window_seconds=60, key_func=lambda req: req.client.host if req.client else "unknown")
async def login(request: Request, body: LoginRequest):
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
