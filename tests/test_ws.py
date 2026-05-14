"""WebSocket + 审批流 + 路由决策 集成测试。

覆盖：ws_handler 消息路由、pending_router 审批流程、connection_manager 广播。
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_TEST_DB_PATH: str | None = None


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    global _TEST_DB_PATH
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_ws_")
    os.close(fd)
    _TEST_DB_PATH = path

    stores = [
        "backend.memory.db", "backend.memory.agent_store",
        "backend.memory.conversation_store", "backend.memory.kb_store",
        "backend.memory.pending_store", "backend.memory.session_store",
        "backend.memory.user_profile_store", "backend.memory.user_store",
    ]
    for mod in stores:
        monkeypatch.setattr(f"{mod}.DB_PATH", path)
    monkeypatch.setattr("backend.memory.db.init_db", _init_test_db)
    asyncio.run(_init_test_db())

    from backend.middleware.rate_limit import _limiter
    _limiter.requests.clear()

    yield
    if os.path.exists(path):
        os.unlink(path)


async def _init_test_db():
    import aiosqlite
    from backend.memory.db import CREATE_SQL
    os.makedirs(os.path.dirname(_TEST_DB_PATH) or ".", exist_ok=True)
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        for stmt in CREATE_SQL:
            await db.execute(stmt)
        await db.commit()


@pytest.fixture
def client():
    from backend.main import app
    return TestClient(app)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. Pending — 审批流
# ═══════════════════════════════════════════════════════════════════════════════


def test_pending_list_empty():
    from backend.memory.pending_store import PendingStore
    import asyncio as _aio
    actions = _aio.run(PendingStore.list_pending("agent-none"))
    assert actions == []


def test_pending_enqueue_and_list():
    from backend.memory.pending_store import PendingStore
    import asyncio as _aio

    async def _run():
        aid = await PendingStore.enqueue("agent-x", "post_to_moments", {"content": "hello"})
        actions = await PendingStore.list_pending("agent-x")
        assert len(actions) == 1
        single = await PendingStore.get(aid)
        assert single["payload"]["content"] == "hello"
    _aio.run(_run())


def test_pending_review_flow():
    from backend.memory.pending_store import PendingStore
    import asyncio as _aio

    async def _run():
        aid = await PendingStore.enqueue("agent-y", "post_to_plaza", {"title": "t", "content": "c"})
        reviewed = await PendingStore.review(aid, "approved", "u-reviewer", "ok")
        assert reviewed["status"] == "approved"
    _aio.run(_run())


# ═══════════════════════════════════════════════════════════════════════════════
# 2. Connection Manager
# ═══════════════════════════════════════════════════════════════════════════════


def test_connection_manager_singleton():
    from backend.ws.connection_manager import manager, ConnectionManager
    assert isinstance(manager, ConnectionManager)


def test_connection_manager_methods_exist():
    from backend.ws.connection_manager import manager
    assert callable(manager.connect)
    assert callable(manager.disconnect)
    assert callable(manager.send_to_user)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. Classifier + Complexity Detector
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_route_escalate_rule():
    from backend.router.classifier import _rule_classify
    result = _rule_classify("我要投诉，问题没有解决")
    assert result["route"] == "fast_path"
    assert result["intent"] == "escalate"


@pytest.mark.asyncio
async def test_route_simple_chinese_reply():
    from backend.router.classifier import _rule_classify
    result = _rule_classify("你好")
    assert result["route"] == "fast_path"
    assert result["intent"] == "reply"


@pytest.mark.asyncio
async def test_route_complexity_detector():
    from backend.router.complexity_detector import is_complex_message
    assert is_complex_message("翻译然后总结") is True
    assert is_complex_message("如果用户拒绝，那么就退款") is True
    assert is_complex_message("好的") is False


# ═══════════════════════════════════════════════════════════════════════════════
# 4. Monitoring / Eval Loggers
# ═══════════════════════════════════════════════════════════════════════════════


def test_structured_logger_creation():
    from backend.monitoring.logger import StructuredLogger
    logger = StructuredLogger("test")
    assert hasattr(logger, "info")
    assert hasattr(logger, "error")


def test_performance_logger_methods():
    from backend.monitoring.logger import StructuredLogger, PerformanceLogger
    perf = PerformanceLogger(StructuredLogger("test"))
    assert callable(perf.log_operation)
    assert callable(perf.log_api_request)


def test_eval_logger_creation():
    from backend.evaluation.eval_logger import EvalLogger
    logger = EvalLogger()
    assert callable(logger.log_turn)
