import json

import aiosqlite

from .db import DB_PATH


class UserProfileStore:
    @staticmethod
    async def get(user_id: str) -> dict:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """
                SELECT language_preference, communication_style, keywords
                FROM user_profiles WHERE user_id = ?
                """,
                (user_id,),
            )
            row = await cur.fetchone()
            if not row:
                await db.execute(
                    "INSERT INTO user_profiles(user_id) VALUES(?)",
                    (user_id,),
                )
                await db.commit()
                return {
                    "user_id": user_id,
                    "language_preference": "zh",
                    "communication_style": "casual",
                    "keywords": [],
                }
        return {
            "user_id": user_id,
            "language_preference": row[0] or "zh",
            "communication_style": row[1] or "casual",
            "keywords": json.loads(row[2]) if row[2] else [],
        }
