"""API 路由层集成测试：auth / pending / eval / classifier + fast_path。
使用 FastAPI TestClient + 临时 SQLite 数据库。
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
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_api_")
    os.close(fd)
    _TEST_DB_PATH = path

    stores = [
        "backend.memory.db", "backend.memory.agent_store",
        "backend.memory.conversation_store", "backend.memory.kb_store",
        "backend.memory.pending_store", "backend.memory.session_store",
        "backend.memory.user_profile_store", "backend.memory.user_store",
        "backend.api.eval_router",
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


def test_register_success(client):
    resp = client.post("/auth/register", json={
        "email": "test@example.com", "nickname": "Tester", "password": "StrongPass123",
    })
    assert resp.status_code == 201
    assert resp.json()["user"]["email"] == "test@example.com"


def test_register_duplicate_email(client):
    client.post("/auth/register", json={
        "email": "dup@example.com", "nickname": "Dup", "password": "StrongPass123",
    })
    resp = client.post("/auth/register", json={
        "email": "dup@example.com", "nickname": "Dup2", "password": "StrongPass123",
    })
    assert resp.status_code == 400


def test_register_weak_password(client):
    resp = client.post("/auth/register", json={
        "email": "weak@example.com", "nickname": "Weak", "password": "short",
    })
    assert resp.status_code == 422


def test_login_success(client):
    client.post("/auth/register", json={
        "email": "login@example.com", "nickname": "U", "password": "StrongPass123",
    })
    resp = client.post("/auth/login", json={
        "email": "login@example.com", "password": "StrongPass123",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()


def test_login_wrong_password(client):
    client.post("/auth/register", json={
        "email": "wp@example.com", "nickname": "WP", "password": "StrongPass123",
    })
    resp = client.post("/auth/login", json={
        "email": "wp@example.com", "password": "WrongPass456",
    })
    assert resp.status_code == 401


def test_eval_stats_empty(client):
    resp = client.get("/eval/stats")
    assert resp.status_code == 200
    assert "route_distribution" in resp.json()


def test_eval_logs_empty(client):
    resp = client.get("/eval/logs?limit=10")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_classifier_translate_rule():
    from backend.router.classifier import _rule_classify
    result = _rule_classify("翻译这段文本")
    assert result["route"] == "fast_path"
    assert result["intent"] == "translate"


def test_classifier_summarize_rule():
    from backend.router.classifier import _rule_classify
    result = _rule_classify("给我总结一下")
    assert result["route"] == "fast_path"
    assert result["intent"] == "summarize"


def test_classifier_complex_message():
    from backend.router.complexity_detector import is_complex_message
    assert is_complex_message("先翻译，然后总结，最后发邮件") is True


def test_classifier_simple_message():
    from backend.router.complexity_detector import is_complex_message
    assert is_complex_message("你好") is False


def test_fast_path_handlers_registered():
    from backend.router.fast_path import FAST_PATH_HANDLERS
    assert "reply" in FAST_PATH_HANDLERS
    assert "translate" in FAST_PATH_HANDLERS
    assert "summarize" in FAST_PATH_HANDLERS
    assert "escalate" in FAST_PATH_HANDLERS


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_validation_error_format(client):
    resp = client.post("/auth/register", json={
        "email": "bad-email", "nickname": "", "password": "x",
    })
    assert resp.status_code == 422


def test_404_not_found(client):
    resp = client.get("/nonexistent/endpoint")
    assert resp.status_code == 404
