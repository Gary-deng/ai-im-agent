import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # LLM
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    FAST_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    # App
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    # JWT
    JWT_SECRET: str = secrets.token_hex(32)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7   # 7 天

    # Routing
    FAST_PATH_CONFIDENCE_THRESHOLD: float = 0.85
    CONTEXT_COMPACT_THRESHOLD: int = 50000
    TOOL_TIMEOUT_SECONDS: float = 5.0
    KEEP_RECENT_TOOL_RESULTS: int = 3

    # KB
    KB_CHUNK_SIZE: int = 512
    KB_CHUNK_OVERLAP: int = 64
    KB_TOP_K: int = 3

    # Upload（相对路径，相对于运行目录）
    UPLOAD_DIR: str = "data/uploads"
    
    # Web Search (optional)
    SERPER_API_KEY: str = ""

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


settings = Settings()
