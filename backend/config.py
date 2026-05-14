import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    # LLM
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "deepseek-v4-flash"
    FAST_MODEL: str = "deepseek-v4-flash"
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    # App
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    # JWT - 必须从环境变量读取，确保每次启动都一致
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7   # 7 天

    @field_validator('JWT_SECRET', mode='before')
    @classmethod
    def validate_jwt_secret(cls, v):
        # 如果未提供，使用生成的密钥但发出警告（开发环境）
        if not v or v == "":
            v = secrets.token_hex(32)
            import logging
            logger = logging.getLogger(__name__)
            logger.warning("⚠️ JWT_SECRET未配置，使用随机生成的值。生产环境必须通过JWT_SECRET环境变量显式设置！")
        # 验证长度
        if len(str(v)) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters long")
        return v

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
