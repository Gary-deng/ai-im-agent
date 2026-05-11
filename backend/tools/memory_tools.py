from ..memory.user_profile_store import UserProfileStore


async def get_user_profile(user_id: str) -> dict:
    return await UserProfileStore.get(user_id)
