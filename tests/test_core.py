"""核心功能单元测试"""

import pytest
import asyncio
import json
import sys
import os
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

# 添加backend到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# 测试配置
pytest_plugins = ('pytest_asyncio',)


@pytest.fixture
def mock_llm_client():
    """Mock LLM客户端"""
    client = MagicMock()
    return client


@pytest.fixture
def mock_db():
    """Mock数据库"""
    db = MagicMock()
    return db


@pytest.fixture
def mock_ws_send():
    """Mock WebSocket发送函数"""
    async def send(data):
        return data
    return send


class TestAgentLoop:
    """Agent执行循环测试"""

    def test_agent_loop_imports(self):
        """测试：Agent Loop模块可以导入"""
        try:
            from backend.harness import agent_loop
            assert hasattr(agent_loop, 'run_agent')
            assert hasattr(agent_loop, '_run_tool')
        except ImportError as e:
            pytest.fail(f"Failed to import agent_loop: {e}")

    def test_agent_config_structure(self):
        """测试：Agent配置结构"""
        agent_config = {
            "name": "Test Agent",
            "system_prompt": "You are a test agent",
            "model_id": "deepseek-v4-flash",
            "temperature": 0.7,
            "max_tokens": 500,
            "tools_config": {},
            "kb_ids": [],
        }

        # 验证必要字段
        assert "name" in agent_config
        assert "system_prompt" in agent_config
        assert "model_id" in agent_config
        assert agent_config["temperature"] == 0.7

    def test_tool_registry_structure(self):
        """测试：工具注册表结构"""
        try:
            from backend.harness.tool_registry import _REGISTRY
            assert isinstance(_REGISTRY, dict)
            # 检查是否有注册的工具
            if len(_REGISTRY) > 0:
                for tool_name, tool_spec in _REGISTRY.items():
                    assert hasattr(tool_spec, 'name')
                    assert hasattr(tool_spec, 'handler')
        except ImportError:
            pytest.skip("Tool registry not available")


class TestClassifier:
    """消息分类器测试"""

    def test_classifier_imports(self):
        """测试：分类器模块可以导入"""
        try:
            from backend.router import classifier
            assert hasattr(classifier, 'route')
            assert hasattr(classifier, '_rule_classify')
        except ImportError as e:
            pytest.fail(f"Failed to import classifier: {e}")

    def test_rule_classify_translate(self):
        """测试：规则匹配翻译意图"""
        from backend.router.classifier import _rule_classify

        result = _rule_classify("请翻译这句话")
        assert result["route"] == "fast_path"
        assert result["intent"] == "translate"

    def test_rule_classify_summarize(self):
        """测试：规则匹配总结意图"""
        from backend.router.classifier import _rule_classify

        result = _rule_classify("请总结一下")
        assert result["route"] == "fast_path"
        assert result["intent"] == "summarize"

    def test_complexity_detector_import(self):
        """测试：复杂度检测器可以导入"""
        try:
            from backend.router.complexity_detector import is_complex_message
            assert callable(is_complex_message)
        except ImportError:
            pytest.skip("Complexity detector not available")

    def test_fast_path_handlers_exist(self):
        """测试：快速路径处理器存在"""
        try:
            from backend.router.fast_path import FAST_PATH_HANDLERS
            assert isinstance(FAST_PATH_HANDLERS, dict)
        except ImportError:
            pytest.skip("Fast path handlers not available")


class TestToolAssembler:
    """工具动态组装测试"""

    def test_tool_assembler_imports(self):
        """测试：工具组装器可以导入"""
        try:
            from backend.harness.tool_assembler import assemble_tools, build_system_prompt
            assert callable(assemble_tools)
            assert callable(build_system_prompt)
        except ImportError as e:
            pytest.fail(f"Failed to import tool_assembler: {e}")

    def test_basic_tool_assembly(self):
        """测试：基本工具组装"""
        from backend.harness.tool_assembler import assemble_tools

        agent_cfg = {
            "name": "Test Agent",
            "tools_config": {},
            "kb_ids": [],
        }
        tools = assemble_tools(agent_cfg)

        # 验证返回是列表
        assert isinstance(tools, list)
        # 验证工具格式
        for tool in tools:
            assert "type" in tool
            assert tool["type"] == "function"
            assert "function" in tool
            assert "name" in tool["function"]

    def test_knowledge_base_injection(self):
        """测试：知识库自动注入"""
        from backend.harness.tool_assembler import assemble_tools

        # 配置有知识库的Agent
        agent_cfg = {
            "name": "KB Agent",
            "tools_config": {},
            "kb_ids": ["kb1", "kb2"],
        }
        tools = assemble_tools(agent_cfg)
        tool_names = [t["function"]["name"] for t in tools]

        # 知识库工具应该被自动注入
        assert "search_knowledge_base" in tool_names

    def test_system_prompt_building(self):
        """测试：系统提示词构建"""
        from backend.harness.tool_assembler import build_system_prompt

        agent_cfg = {
            "system_prompt": "You are a helpful assistant",
            "kb_ids": ["kb1"],
            "kb_must_cite": True,
        }
        prompt = build_system_prompt(agent_cfg)

        assert isinstance(prompt, str)
        assert len(prompt) > 0
        assert "You are a helpful assistant" in prompt


class TestPasswordValidation:
    """密码强度验证测试"""

    def test_password_too_short(self):
        """测试：密码过短"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(
                email="test@example.com",
                nickname="test",
                password="Abc1"
            )

        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert "至少需要8个字符" in str(errors[0]['msg'])

    def test_password_missing_uppercase(self):
        """测试：密码缺少大写字母"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(
                email="test@example.com",
                nickname="test",
                password="password123"
            )

        errors = exc_info.value.errors()
        assert any("大写字母" in str(e['msg']) for e in errors)

    def test_password_missing_lowercase(self):
        """测试：密码缺少小写字母"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(
                email="test@example.com",
                nickname="test",
                password="PASSWORD123"
            )

        errors = exc_info.value.errors()
        assert any("小写字母" in str(e['msg']) for e in errors)

    def test_password_missing_digit(self):
        """测试：密码缺少数字"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(
                email="test@example.com",
                nickname="test",
                password="PasswordABC"
            )

        errors = exc_info.value.errors()
        assert any("数字" in str(e['msg']) for e in errors)

    def test_password_valid(self):
        """测试：有效密码"""
        from backend.api.auth_router import RegisterRequest

        req = RegisterRequest(
            email="test@example.com",
            nickname="test",
            password="ValidPass123"
        )
        assert req.password == "ValidPass123"
        assert req.email == "test@example.com"


class TestRateLimiter:
    """速率限制器测试"""

    def test_rate_limit_allows_within_limit(self):
        """测试：在限制内允许请求"""
        from backend.middleware.rate_limit import RateLimiter

        limiter = RateLimiter()
        for i in range(5):
            assert limiter.is_allowed("client1", limit=5, window_seconds=60) is True

    def test_rate_limit_blocks_exceeded(self):
        """测试：超过限制时阻止"""
        from backend.middleware.rate_limit import RateLimiter

        limiter = RateLimiter()
        for i in range(5):
            limiter.is_allowed("client1", limit=5, window_seconds=60)
        # 第6个请求应该被拒绝
        assert limiter.is_allowed("client1", limit=5, window_seconds=60) is False

    def test_rate_limit_per_client(self):
        """测试：按客户端限制"""
        from backend.middleware.rate_limit import RateLimiter

        limiter = RateLimiter()
        # client1 达到限制
        for i in range(3):
            limiter.is_allowed("client1", limit=3, window_seconds=60)

        # client2 仍然在限制内
        assert limiter.is_allowed("client2", limit=3, window_seconds=60) is True
        # client1 被限制
        assert limiter.is_allowed("client1", limit=3, window_seconds=60) is False

    def test_rate_limit_window_expiry(self):
        """测试：时间窗口过期"""
        from backend.middleware.rate_limit import RateLimiter
        from datetime import datetime, timedelta

        limiter = RateLimiter()
        # 记录请求
        limiter.is_allowed("client1", limit=1, window_seconds=1)

        # 窗口还未过期，应该被限制
        assert limiter.is_allowed("client1", limit=1, window_seconds=1) is False

        # 等待1.1秒让窗口过期
        import time
        time.sleep(1.1)

        # 窗口已过期，应该允许新请求
        assert limiter.is_allowed("client1", limit=1, window_seconds=1) is True


class TestExceptionHandling:
    """异常处理测试"""

    def test_validation_error_format(self):
        """测试：验证错误响应格式"""
        from pydantic import ValidationError
        from backend.api.auth_router import RegisterRequest

        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(
                email="invalid-email",
                nickname="",
                password="weak"
            )

        errors = exc_info.value.errors()
        assert isinstance(errors, list)
        assert len(errors) > 0
        assert 'type' in errors[0]
        assert 'msg' in errors[0]
        assert 'loc' in errors[0]

    def test_constants_import(self):
        """测试：常量可以正确导入"""
        from backend.constants import (
            MessageTypes, ErrorMessages, DefaultValues,
            RateLimits, SessionKeys, Routes
        )
        assert MessageTypes is not None
        assert ErrorMessages is not None


class TestConstants:
    """常量定义测试"""

    def test_message_types_defined(self):
        """测试：消息类型常量定义"""
        from backend.constants import MessageTypes

        assert MessageTypes.CHAT_MESSAGE == "chat_message"
        assert MessageTypes.AGENT_REPLY_CHUNK == "agent_reply_chunk"
        assert MessageTypes.ROUTING == "routing"
        assert MessageTypes.TOOL_CALL_START == "tool_call_start"
        assert hasattr(MessageTypes, 'MESSAGE')

    def test_error_messages_defined(self):
        """测试：错误消息常量定义"""
        from backend.constants import ErrorMessages

        assert ErrorMessages.INVALID_CREDENTIALS
        assert ErrorMessages.EMAIL_ALREADY_REGISTERED
        assert ErrorMessages.PASSWORD_TOO_SHORT
        assert len(ErrorMessages.INVALID_CREDENTIALS) > 0

    def test_default_values_defined(self):
        """测试：默认值常量定义"""
        from backend.constants import DefaultValues

        assert DefaultValues.DEFAULT_TEMPERATURE == 0.2
        assert DefaultValues.DEFAULT_MAX_TOKENS == 4000
        assert DefaultValues.DEFAULT_KB_TOP_K == 3
        assert "AI 助手" in DefaultValues.DEFAULT_WELCOME_MESSAGE

    def test_rate_limits_defined(self):
        """测试：速率限制常量定义"""
        from backend.constants import RateLimits

        assert RateLimits.LOGIN_ATTEMPTS_PER_MINUTE == 5
        assert RateLimits.REGISTER_ATTEMPTS_PER_HOUR == 10
        assert RateLimits.WEBSOCKET_MESSAGES_PER_MINUTE == 100

    def test_routes_defined(self):
        """测试：路由常量定义"""
        from backend.constants import Routes

        assert Routes.FAST_PATH == "fast_path"
        assert Routes.AGENT_LOOP == "agent_loop"
        assert Routes.LLM_CLASSIFY == "llm_classify"

    def test_session_keys_defined(self):
        """测试：会话关键字段常量"""
        from backend.constants import SessionKeys

        assert SessionKeys.SESSION_ID == "session_id"
        assert SessionKeys.USER_ID == "user_id"
        assert SessionKeys.AGENT_ID == "agent_id"
        assert SessionKeys.CONVERSATION_ID == "conversation_id"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
