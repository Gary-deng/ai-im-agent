import uuid
from datetime import datetime, timezone

import aiosqlite
from passlib.context import CryptContext

from .db import DB_PATH

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


class UserStore:
    @staticmethod
    def hash_password(password: str) -> str:
        return pwd_ctx.hash(password)

    @staticmethod
    def verify_password(password: str, hashed: str) -> bool:
        return pwd_ctx.verify(password, hashed)

    @staticmethod
    async def create(email: str, nickname: str, password: str) -> dict:
        user_id = str(uuid.uuid4())
        hashed = UserStore.hash_password(password)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO users (id, email, nickname, password_hash) VALUES (?, ?, ?, ?)",
                (user_id, email, nickname, hashed),
            )
            await db.commit()
        return {"id": user_id, "email": email, "nickname": nickname}

    @staticmethod
    async def get_by_email(email: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM users WHERE email = ?", (email,)) as cur:
                row = await cur.fetchone()
        return dict(row) if row else None

    @staticmethod
    async def get_by_id(user_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM users WHERE id = ?", (user_id,)) as cur:
                row = await cur.fetchone()
        return dict(row) if row else None

    @staticmethod
    async def list_all() -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, email, nickname, avatar_url, bio, created_at FROM users ORDER BY created_at DESC"
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]
