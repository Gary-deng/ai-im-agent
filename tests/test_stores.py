"""数据存储层单元测试：覆盖 backend/memory/ 全部 Store 类的 CRUD 操作。

使用临时 SQLite 数据库隔离，不污染 data/app.db。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_TEST_DB_PATH: str | None = None


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    """每次测试使用独立临时数据库。"""
    global _TEST_DB_PATH
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_stores_")
    os.close(fd)
    _TEST_DB_PATH = path

    # 覆盖所有 store 模块导入的 DB_PATH
    stores = [
        "backend.memory.db",
        "backend.memory.agent_store",
        "backend.memory.conversation_store",
        "backend.memory.kb_store",
        "backend.memory.pending_store",
        "backend.memory.session_store",
        "backend.memory.summary_store",
        "backend.memory.user_profile_store",
        "backend.memory.user_store",
    ]
    for mod in stores:
        monkeypatch.setattr(f"{mod}.DB_PATH", path)

    monkeypatch.setattr("backend.memory.db.init_db", _init_test_db)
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


# ═══════════════════════════════════════════════════════════════════════════════
# 1. UserStore — 用户账号管理
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_user_create_and_get():
    from backend.memory.user_store import UserStore

    await _init_test_db()
    user = await UserStore.create("alice@test.com", "Alice", "StrongPass123")
    assert user["email"] == "alice@test.com"
    assert user["nickname"] == "Alice"
    assert "id" in user

    fetched = await UserStore.get_by_id(user["id"])
    assert fetched["email"] == "alice@test.com"


@pytest.mark.asyncio
async def test_user_get_by_email():
    from backend.memory.user_store import UserStore

    await _init_test_db()
    await UserStore.create("bob@test.com", "Bob", "StrongPass123")
    user = await UserStore.get_by_email("bob@test.com")
    assert user is not None
    assert user["nickname"] == "Bob"


@pytest.mark.asyncio
async def test_user_get_by_email_nonexistent():
    from backend.memory.user_store import UserStore

    await _init_test_db()
    assert await UserStore.get_by_email("nobody@test.com") is None


def test_password_hash_and_verify():
    from backend.memory.user_store import UserStore

    hashed = UserStore.hash_password("MySecret123")
    assert hashed != "MySecret123"
    assert UserStore.verify_password("MySecret123", hashed) is True
    assert UserStore.verify_password("WrongPassword", hashed) is False


@pytest.mark.asyncio
async def test_user_list_all():
    from backend.memory.user_store import UserStore

    await _init_test_db()
    await UserStore.create("c1@test.com", "C1", "StrongPass123")
    await UserStore.create("c2@test.com", "C2", "StrongPass123")
    users = await UserStore.list_all()
    assert len(users) >= 2


# ═══════════════════════════════════════════════════════════════════════════════
# 2. SessionStore — 会话管理
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_session_ensure_and_get():
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    await SessionStore.ensure("sess-a", "user-a")
    session = await SessionStore.get("sess-a")
    assert session is not None
    assert session["user_id"] == "user-a"
    assert session["is_escalated"] is False


@pytest.mark.asyncio
async def test_session_ensure_idempotent():
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    await SessionStore.ensure("sess-b", "user-b")
    await SessionStore.ensure("sess-b", "user-b")  # 不应抛异常
    session = await SessionStore.get("sess-b")
    assert session["user_id"] == "user-b"


@pytest.mark.asyncio
async def test_session_set_escalated():
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    await SessionStore.ensure("sess-esc", "user-esc")
    await SessionStore.set_escalated("sess-esc", True)
    session = await SessionStore.get("sess-esc")
    assert session["is_escalated"] is True


@pytest.mark.asyncio
async def test_session_set_complex():
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    await SessionStore.ensure("sess-cpx", "user-cpx")
    await SessionStore.set_complex("sess-cpx", True)
    session = await SessionStore.get("sess-cpx")
    assert session["is_complex_session"] is True


@pytest.mark.asyncio
async def test_session_get_nonexistent():
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    assert await SessionStore.get("no-such-session") is None


# ═══════════════════════════════════════════════════════════════════════════════
# 3. ConversationStore — 消息存储
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_conversation_add_and_get_recent():
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    msg_id = await ConversationStore.add_message(
        session_id="sess-c1", role="user", content="Hello",
        conversation_id="conv-c1", sender_id="user-1",
    )
    assert msg_id

    recent = await ConversationStore.get_recent("sess-c1", limit=10)
    assert len(recent) == 1
    assert recent[0]["content"] == "Hello"
    assert recent[0]["role"] == "user"


@pytest.mark.asyncio
async def test_conversation_get_recent_order():
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    await ConversationStore.add_message("sess-c2", "user", "msg1", conversation_id="conv-c2")
    await ConversationStore.add_message("sess-c2", "assistant", "msg2", conversation_id="conv-c2")

    recent = await ConversationStore.get_recent("sess-c2", limit=10)
    assert len(recent) == 2
    contents = {r["content"] for r in recent}
    assert contents == {"msg1", "msg2"}


@pytest.mark.asyncio
async def test_conversation_get_by_conversation():
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    for i in range(5):
        await ConversationStore.add_message(
            "sess-c3", "user", f"msg{i}", conversation_id="conv-c3"
        )

    msgs = await ConversationStore.get_by_conversation("conv-c3", limit=3)
    assert len(msgs) == 3


@pytest.mark.asyncio
async def test_conversation_get_by_conversation_with_offset():
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    for i in range(5):
        await ConversationStore.add_message(
            "sess-c4", "user", f"msg{i}", conversation_id="conv-c4"
        )

    # offset=4 → 只返回最后 1 条
    msgs = await ConversationStore.get_by_conversation("conv-c4", limit=10, offset=4)
    assert len(msgs) == 1


# ═══════════════════════════════════════════════════════════════════════════════
# 4. AgentStore — Agent 配置管理
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_agent_create_and_get():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    agent = await AgentStore.create("owner-1", {
        "name": "客服助手",
        "system_prompt": "你是客服。",
        "tools_config": {"search_knowledge_base": True},
        "kb_ids": ["kb-1"],
    })
    assert agent["name"] == "客服助手"
    assert agent["owner_id"] == "owner-1"
    assert agent["tools_config"]["search_knowledge_base"] is True
    assert agent["kb_ids"] == ["kb-1"]


@pytest.mark.asyncio
async def test_agent_list_by_owner():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    await AgentStore.create("owner-2", {"name": "Agent A"})
    await AgentStore.create("owner-2", {"name": "Agent B"})
    await AgentStore.create("owner-3", {"name": "Agent C"})

    owned = await AgentStore.list_by_owner("owner-2")
    assert len(owned) == 2
    names = {a["name"] for a in owned}
    assert names == {"Agent A", "Agent B"}


@pytest.mark.asyncio
async def test_agent_update():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    agent = await AgentStore.create("owner-4", {"name": "Old Name"})
    updated = await AgentStore.update(agent["id"], {"name": "New Name", "temperature": 0.5})
    assert updated["name"] == "New Name"
    assert updated["temperature"] == 0.5


@pytest.mark.asyncio
async def test_agent_set_status():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    agent = await AgentStore.create("owner-5", {"name": "To Archive"})
    await AgentStore.set_status(agent["id"], "archived")
    fetched = await AgentStore.get(agent["id"])
    assert fetched["status"] == "archived"


@pytest.mark.asyncio
async def test_agent_get_nonexistent():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    assert await AgentStore.get("no-such-agent") is None


@pytest.mark.asyncio
async def test_agent_get_stats_empty():
    from backend.memory.agent_store import AgentStore

    await _init_test_db()
    agent = await AgentStore.create("owner-6", {"name": "Stats Agent"})
    stats = await AgentStore.get_stats(agent["id"])
    assert stats["total_calls"] == 0
    assert stats["feedback"]["good"] == 0


# ═══════════════════════════════════════════════════════════════════════════════
# 5. KbStore — 知识库存储
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_kb_create_and_list():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-1", "产品手册", "产品相关知识")
    assert kb["name"] == "产品手册"
    assert kb["owner_id"] == "owner-1"

    kbs = await KbStore.list_kbs("owner-1")
    assert len(kbs) >= 1


@pytest.mark.asyncio
async def test_kb_get():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-2", "FAQ")
    fetched = await KbStore.get_kb(kb["id"])
    assert fetched["name"] == "FAQ"


@pytest.mark.asyncio
async def test_kb_add_document():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-3", "Docs")
    doc = await KbStore.add_document(kb["id"], "manual.pdf", "pdf", "/uploads/manual.pdf", 1024)
    assert doc["filename"] == "manual.pdf"
    assert doc["status"] == "pending"


@pytest.mark.asyncio
async def test_kb_set_doc_status():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-4", "Docs")
    doc = await KbStore.add_document(kb["id"], "guide.txt", "txt", "/uploads/guide.txt")
    await KbStore.set_doc_status(doc["id"], "ready", chunk_count=5)
    fetched = await KbStore.get_document(doc["id"])
    assert fetched["status"] == "ready"
    assert fetched["chunk_count"] == 5


@pytest.mark.asyncio
async def test_kb_save_and_get_chunks():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-5", "Chunks KB")
    doc = await KbStore.add_document(kb["id"], "data.txt", "txt", "/uploads/data.txt")

    chunks = [
        {
            "id": "chunk-1", "doc_id": doc["id"], "kb_id": kb["id"],
            "chunk_index": 0, "content": "这是第一段内容。",
            "token_count": 5, "embedding": [0.1, 0.2, 0.3],
        },
        {
            "id": "chunk-2", "doc_id": doc["id"], "kb_id": kb["id"],
            "chunk_index": 1, "content": "这是第二段内容。",
            "token_count": 5, "embedding": [0.4, 0.5, 0.6],
        },
    ]
    await KbStore.save_chunks(chunks)

    loaded = await KbStore.get_chunks_for_kb(kb["id"])
    assert len(loaded) == 2
    assert loaded[0]["content"] == "这是第一段内容。"
    assert loaded[0]["embedding"] == [0.1, 0.2, 0.3]


@pytest.mark.asyncio
async def test_kb_delete_document():
    from backend.memory.kb_store import KbStore

    await _init_test_db()
    kb = await KbStore.create_kb("owner-6", "Del KB")
    doc = await KbStore.add_document(kb["id"], "tmp.txt", "txt", "/uploads/tmp.txt")
    await KbStore.save_chunks([{
        "id": "c1", "doc_id": doc["id"], "kb_id": kb["id"],
        "chunk_index": 0, "content": "tmp", "embedding": [0.0],
    }])
    await KbStore.delete_document(doc["id"])
    assert await KbStore.get_document(doc["id"]) is None
    assert await KbStore.get_chunks_for_kb(kb["id"]) == []


# ═══════════════════════════════════════════════════════════════════════════════
# 6. PendingStore — 人工审批待办
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_pending_enqueue_and_get():
    from backend.memory.pending_store import PendingStore

    await _init_test_db()
    action_id = await PendingStore.enqueue(
        "agent-a", "post_to_moments",
        {"content": "测试文案", "user_id": "user-x"},
    )
    assert action_id

    action = await PendingStore.get(action_id)
    assert action is not None
    assert action["action_type"] == "post_to_moments"
    assert action["status"] == "pending"
    assert action["payload"]["content"] == "测试文案"


@pytest.mark.asyncio
async def test_pending_list_filtered():
    from backend.memory.pending_store import PendingStore

    await _init_test_db()
    await PendingStore.enqueue("agent-a", "post_to_moments", {"content": "a1"})
    await PendingStore.enqueue("agent-a", "post_to_plaza", {"content": "a2"})
    await PendingStore.enqueue("agent-b", "post_to_moments", {"content": "b1"})

    a_pending = await PendingStore.list_pending("agent-a")
    assert len(a_pending) == 2

    b_pending = await PendingStore.list_pending("agent-b")
    assert len(b_pending) == 1


@pytest.mark.asyncio
async def test_pending_review_approved():
    from backend.memory.pending_store import PendingStore

    await _init_test_db()
    action_id = await PendingStore.enqueue("agent-c", "send_summary", {"summary": "test"})
    reviewed = await PendingStore.review(action_id, "approved", "user-reviewer", "同意")
    assert reviewed["status"] == "approved"
    assert reviewed["reviewed_by"] == "user-reviewer"


@pytest.mark.asyncio
async def test_pending_review_rejected():
    from backend.memory.pending_store import PendingStore

    await _init_test_db()
    action_id = await PendingStore.enqueue("agent-d", "post_to_plaza", {"content": "no"})
    reviewed = await PendingStore.review(action_id, "rejected", "user-reviewer", "不合适")
    assert reviewed["status"] == "rejected"


@pytest.mark.asyncio
async def test_pending_expire_overdue():
    from backend.memory.pending_store import PendingStore

    await _init_test_db()
    # 创建一个已过期的 pending action (expires_in_seconds=0)
    action_id = await PendingStore.enqueue(
        "agent-e", "post_to_moments", {"content": "expired"},
        expires_in_seconds=0,
    )
    import asyncio
    await asyncio.sleep(0.1)
    count = await PendingStore.expire_overdue()
    # 应该至少标记了 1 条为 expired
    action = await PendingStore.get(action_id)
    assert action["status"] == "expired"


# ═══════════════════════════════════════════════════════════════════════════════
# 7. UserProfileStore — 用户画像
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_user_profile_get_default():
    from backend.memory.user_profile_store import UserProfileStore

    await _init_test_db()
    profile = await UserProfileStore.get("user-new")
    assert profile["user_id"] == "user-new"
    assert profile["language_preference"] == "zh"
    assert profile["communication_style"] == "casual"


@pytest.mark.asyncio
async def test_user_profile_persists():
    from backend.memory.user_profile_store import UserProfileStore

    await _init_test_db()
    # 首次调用创建默认
    await UserProfileStore.get("user-persist")
    # 再次调用应返回已保存的
    profile = await UserProfileStore.get("user-persist")
    assert profile["user_id"] == "user-persist"
