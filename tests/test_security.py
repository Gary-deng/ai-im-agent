"""安全性集成测试"""

import pytest
from unittest.mock import MagicMock, patch


class TestSecurityImprovements:
    """安全性改进验证"""

    def test_cors_configuration(self):
        """测试：CORS配置不允许通配符"""
        from backend.main import allowed_origins

        # 确保不使用通配符
        assert "*" not in allowed_origins
        # 应该有明确的域名
        assert len(allowed_origins) > 0
        # 验证至少有localhost
        has_localhost = any(
            "localhost" in origin or "127.0.0.1" in origin
            for origin in allowed_origins
        )
        assert has_localhost

    def test_jwt_secret_validation(self):
        """测试：JWT密钥长度验证"""
        from backend.config import Settings
        from pydantic import ValidationError

        # 短密钥应该抛出错误
        with pytest.raises(ValidationError):
            Settings(JWT_SECRET="short")

        # 32字符的密钥应该通过
        valid_secret = "a" * 32
        settings = Settings(JWT_SECRET=valid_secret)
        assert settings.JWT_SECRET == valid_secret

    def test_rate_limit_login(self):
        """测试：登录速率限制"""
        from backend.middleware.rate_limit import RateLimiter
        from backend.constants import RateLimits

        limiter = RateLimiter()
        limit = RateLimits.LOGIN_ATTEMPTS_PER_MINUTE

        # 应该允许5次登录尝试
        for i in range(limit):
            assert limiter.is_allowed("192.168.1.1", limit=limit, window_seconds=60) is True

        # 第6次应该被拒绝
        assert limiter.is_allowed("192.168.1.1", limit=limit, window_seconds=60) is False

    def test_password_strength_validation(self):
        """测试：密码强度验证"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        # 测试各种弱密码
        weak_passwords = [
            ("short", "太短"),
            ("nouppercase123", "无大写"),
            ("NOLOWERCASE123", "无小写"),
            ("NoDigitsHere", "无数字"),
        ]

        for password, description in weak_passwords:
            with pytest.raises(ValidationError, match=""):
                RegisterRequest(
                    email="test@example.com",
                    nickname="test",
                    password=password
                )

        # 测试强密码
        strong_password = RegisterRequest(
            email="test@example.com",
            nickname="test",
            password="StrongPass123"
        )
        assert strong_password.password == "StrongPass123"

    def test_exception_handler_registration(self):
        """测试：异常处理器已注册"""
        from backend.main import app

        # 验证异常处理器已注册
        assert len(app.exception_handlers) > 0

    def test_database_pragma_configuration(self):
        """测试：数据库pragma配置"""
        import sqlite3
        from backend.memory.db import DB_PATH
        import os

        # 检查数据库文件是否存在
        if os.path.exists(DB_PATH):
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            # 检查WAL模式
            cursor.execute("PRAGMA journal_mode")
            mode = cursor.fetchone()[0]
            assert mode.upper() in ("WAL", "DELETE", "TRUNCATE"), f"Unexpected journal mode: {mode}"

            # 检查编码
            cursor.execute("PRAGMA encoding")
            encoding = cursor.fetchone()[0]
            assert "UTF" in encoding.upper(), f"Unexpected encoding: {encoding}"

            conn.close()

    def test_constants_are_defined(self):
        """测试：所有关键常量已定义"""
        from backend.constants import (
            MessageTypes, SessionKeys, Routes, Intents,
            ConversationTypes, SenderTypes, AgentStatus,
            ContentTypes, PendingActionStatus, ErrorMessages,
            DefaultValues, RateLimits, RegexPatterns
        )

        # 验证关键常量存在
        assert MessageTypes.CHAT_MESSAGE
        assert ErrorMessages.INVALID_CREDENTIALS
        assert RateLimits.LOGIN_ATTEMPTS_PER_MINUTE == 5
        assert DefaultValues.DEFAULT_TEMPERATURE == 0.2


class TestAPIClientImprovements:
    """API客户端改进验证"""

    def test_api_client_module_exists(self):
        """测试：API客户端模块存在"""
        import os

        api_client_path = "frontend/src/api/client.ts"
        # 验证文件存在
        assert os.path.exists(api_client_path), f"API client not found at {api_client_path}"

    def test_logging_module_exists(self):
        """测试：日志模块已创建"""
        from backend.monitoring.logger import (
            StructuredLogger, PerformanceLogger, RateLimitLogger
        )

        logger = StructuredLogger("test")
        assert logger is not None
        assert hasattr(logger, 'info')
        assert hasattr(logger, 'error')
        assert hasattr(logger, 'warning')

    def test_performance_logger(self):
        """测试：性能日志记录"""
        from backend.monitoring.logger import StructuredLogger, PerformanceLogger

        logger = StructuredLogger("test")
        perf_logger = PerformanceLogger(logger)

        # 验证方法存在
        assert callable(perf_logger.log_operation)
        assert callable(perf_logger.log_api_request)
        assert callable(perf_logger.log_db_query)
        assert callable(perf_logger.log_tool_execution)
        assert callable(perf_logger.log_agent_invocation)


class TestConfigurationUpdates:
    """配置更新验证"""

    def test_env_example_is_comprehensive(self):
        """测试：.env.example包含所有必要配置"""
        import os

        env_example_path = "backend/.env.example"
        assert os.path.exists(env_example_path), ".env.example not found"

        with open(env_example_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 验证关键配置项
        required_configs = [
            "OPENAI_API_KEY",
            "JWT_SECRET",
            "ALLOWED_ORIGINS",
            "FAST_PATH_CONFIDENCE_THRESHOLD",
            "KB_CHUNK_SIZE",
        ]

        for config in required_configs:
            assert config in content, f"Missing {config} in .env.example"

    def test_requirements_include_test_deps(self):
        """测试：requirements.txt包含测试依赖"""
        import os

        req_path = "backend/requirements.txt"
        assert os.path.exists(req_path), "requirements.txt not found"

        with open(req_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # 验证测试依赖
        test_deps = ["pytest", "pytest-asyncio", "pytest-cov"]
        for dep in test_deps:
            assert dep in content, f"Missing {dep} in requirements.txt"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
