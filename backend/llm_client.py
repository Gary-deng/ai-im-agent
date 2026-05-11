from openai import AsyncOpenAI

from .config import settings


def get_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY or "EMPTY",
        base_url=settings.OPENAI_BASE_URL,
    )


def has_real_llm() -> bool:
    return bool(settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.strip())
