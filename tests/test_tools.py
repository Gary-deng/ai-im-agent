"""工具体系单元测试：覆盖 backend/tools/ 全部 10 个工具文件的 Mock 路径。

每个工具函数在无真实 LLM / 无 Serper key 时的降级路径是确定的，
本测试文件以 Mock 模式验证这些核心逻辑。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

# 确保 backend 在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# ── 隔离数据库 ──────────────────────────────────────────────────────────────────
_TEST_DB_PATH: str | None = None


@pytest.fixture(autouse=True)
def _isolate_db(monkeypatch):
    """每个测试使用独立的临时 SQLite 数据库，避免污染 data/app.db。"""
    global _TEST_DB_PATH
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_tools_")
    os.close(fd)
    _TEST_DB_PATH = path
    monkeypatch.setattr("backend.memory.db.DB_PATH", path)
    monkeypatch.setattr("backend.tools.escalation_tools.DB_PATH", path)
    monkeypatch.setattr("backend.tools.group_tools.DB_PATH", path)
    monkeypatch.setattr("backend.tools.social_tools.DB_PATH", path)
    monkeypatch.setattr("backend.tools.lead_tools.DB_PATH", path)
    monkeypatch.setattr("backend.memory.user_profile_store.DB_PATH", path)
    monkeypatch.setattr("backend.memory.session_store.DB_PATH", path)
    monkeypatch.setattr("backend.memory.conversation_store.DB_PATH", path)
    monkeypatch.setattr("backend.memory.db.init_db", _init_test_db)
    yield
    if os.path.exists(path):
        os.unlink(path)


async def _init_test_db():
    """为测试创建最小表结构。"""
    import aiosqlite
    from backend.memory.db import CREATE_SQL

    os.makedirs(os.path.dirname(_TEST_DB_PATH) or ".", exist_ok=True)
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        for stmt in CREATE_SQL:
            await db.execute(stmt)
        await db.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# 1. escalate_tools — 升级人工
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_escalate_to_human_creates_ticket():
    from backend.tools.escalation_tools import escalate_to_human

    await _init_test_db()
    result = await escalate_to_human("sess-1", "user-1", "问题无法解决")

    assert result["ticket_id"].startswith("TK-")
    assert len(result["ticket_id"]) == 11  # TK- + 8 hex


@pytest.mark.asyncio
async def test_escalate_to_human_sets_session_escalated():
    from backend.tools.escalation_tools import escalate_to_human
    from backend.memory.session_store import SessionStore

    await _init_test_db()
    await SessionStore.ensure("sess-esc", "user-esc")
    await escalate_to_human("sess-esc", "user-esc", "投诉")

    session = await SessionStore.get("sess-esc")
    assert session["is_escalated"] == 1


# ═══════════════════════════════════════════════════════════════════════════════
# 2. group_tools — 群聊
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_list_user_groups_empty():
    from backend.tools.group_tools import list_user_groups

    await _init_test_db()
    result = await list_user_groups("user-no-groups")
    assert result == []


@pytest.mark.asyncio
async def test_list_user_groups_with_membership():
    import aiosqlite
    from backend.tools.group_tools import list_user_groups

    await _init_test_db()
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute(
            "INSERT INTO groups(id, name, owner_id) VALUES(?,?,?)",
            ("g1", "测试群", "owner-1"),
        )
        await db.execute(
            "INSERT INTO group_members(group_id, user_id) VALUES(?,?)",
            ("g1", "user-1"),
        )
        await db.commit()

    result = await list_user_groups("user-1")
    assert len(result) == 1
    assert result[0]["name"] == "测试群"
    assert result[0]["member_count"] == 1


@pytest.mark.asyncio
async def test_summarize_group_chat_empty():
    from backend.tools.group_tools import summarize_group_chat

    await _init_test_db()
    result = await summarize_group_chat("g-nonexistent", limit=50)
    assert "暂无消息记录" in result


# ═══════════════════════════════════════════════════════════════════════════════
# 3. im_tools — IM 基础操作
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_conversation_history_empty():
    from backend.tools.im_tools import get_conversation_history

    await _init_test_db()
    result = await get_conversation_history("sess-empty", limit=10)
    assert result == []


@pytest.mark.asyncio
async def test_send_reply_stores_message():
    import aiosqlite
    from backend.tools.im_tools import send_reply
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    await ConversationStore.add_message(
        session_id="sess-im", role="user", content="你好",
        conversation_id="conv-im",
    )
    result = await send_reply("你好，有什么可以帮你的？", session_id="sess-im", conversation_id="conv-im")
    assert result == "ok"

    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id=? AND role='assistant'",
            ("sess-im",),
        )
        row = await cur.fetchone()
    assert row[0] >= 1


# ═══════════════════════════════════════════════════════════════════════════════
# 4. knowledge_tools — 知识库搜索（legacy mock）
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_search_knowledge_base_hit():
    from backend.tools.knowledge_tools import search_knowledge_base

    result = await search_knowledge_base("退款", top_k=2)
    assert len(result) >= 1
    assert "退款" in result[0]["text"]


@pytest.mark.asyncio
async def test_search_knowledge_base_miss():
    from backend.tools.knowledge_tools import search_knowledge_base

    result = await search_knowledge_base("xyz不存在", top_k=2)
    assert result == []


# ═══════════════════════════════════════════════════════════════════════════════
# 5. memory_tools — 用户画像
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_user_profile_creates_default():
    from backend.tools.memory_tools import get_user_profile

    await _init_test_db()
    profile = await get_user_profile("user-new")
    assert profile["user_id"] == "user-new"
    assert profile["language_preference"] == "zh"
    assert profile["communication_style"] == "casual"


# ═══════════════════════════════════════════════════════════════════════════════
# 6. summary_tools — 对话总结
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_summarize_conversation_empty():
    from backend.tools.summary_tools import summarize_conversation

    await _init_test_db()
    result = await summarize_conversation("sess-none")
    assert "暂无可总结" in result


@pytest.mark.asyncio
async def test_summarize_conversation_with_messages():
    from backend.tools.summary_tools import summarize_conversation
    from backend.memory.conversation_store import ConversationStore

    await _init_test_db()
    await ConversationStore.add_message(session_id="sess-sum", role="user", content="如何退款？")
    await ConversationStore.add_message(session_id="sess-sum", role="assistant", content="请查看退款政策。")

    result = await summarize_conversation("sess-sum", limit=20)
    assert "退款" in result


# ═══════════════════════════════════════════════════════════════════════════════
# 7. translation_tools — 翻译
# ═══════════════════════════════════════════════════════════════════════════════


def test_detect_language_zh():
    from backend.tools.translation_tools import detect_language
    import asyncio

    assert asyncio.run(detect_language("你好世界")) == "zh"


def test_detect_language_en():
    from backend.tools.translation_tools import detect_language
    import asyncio

    assert asyncio.run(detect_language("hello world")) == "en"


@pytest.mark.asyncio
async def test_translate_text_mock_en_to_zh(monkeypatch):
    monkeypatch.setattr("backend.tools.translation_tools.has_real_llm", lambda: False)
    from backend.tools.translation_tools import translate_text

    # 无 LLM → Mock 路径
    result = await translate_text("hello", "zh")
    assert "[Mock" in result
    assert "中文" in result


@pytest.mark.asyncio
async def test_translate_text_mock_zh_to_en(monkeypatch):
    monkeypatch.setattr("backend.tools.translation_tools.has_real_llm", lambda: False)
    from backend.tools.translation_tools import translate_text

    result = await translate_text("你好", "en")
    assert "[Mock Translation" in result
    assert "English" in result


@pytest.mark.asyncio
async def test_translate_text_same_lang_noop():
    from backend.tools.translation_tools import translate_text

    result = await translate_text("你好", "zh")
    assert result == "你好"


# ═══════════════════════════════════════════════════════════════════════════════
# 8. web_search_tool — 联网搜索
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_web_search_mock(monkeypatch):
    # 确保 SERPER_API_KEY 为空
    monkeypatch.setattr("backend.tools.web_search_tool.settings.SERPER_API_KEY", "")
    from backend.tools.web_search_tool import web_search

    result = await web_search("测试搜索")
    data = json.loads(result)
    assert len(data) >= 1
    assert "Mock" in data[0]["title"]


# ═══════════════════════════════════════════════════════════════════════════════
# 9. social_tools — 社交发帖
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_post_to_moments():
    import aiosqlite
    from backend.tools.social_tools import post_to_moments

    await _init_test_db()
    result = await post_to_moments("今天天气真好！", "user-social")

    assert result["success"] is True
    assert result["platform"] == "moments"
    assert result["content"] == "今天天气真好！"

    # 验证数据库写入
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        cur = await db.execute(
            "SELECT author_id, content, source FROM moments WHERE id=?",
            (result["post_id"],),
        )
        row = await cur.fetchone()
    assert row[0] == "user-social"
    assert row[2] == "agent"


@pytest.mark.asyncio
async def test_post_to_plaza():
    import aiosqlite
    from backend.tools.social_tools import post_to_plaza

    await _init_test_db()
    result = await post_to_plaza("促销活动", "全场8折，欢迎选购", "其他", "user-social")

    assert result["success"] is True
    assert result["platform"] == "plaza"
    assert result["title"] == "促销活动"

    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        cur = await db.execute(
            "SELECT title, content, source FROM plaza_posts WHERE id=?",
            (result["post_id"],),
        )
        row = await cur.fetchone()
    assert row[0] == "促销活动"
    assert row[2] == "agent"


@pytest.mark.asyncio
async def test_send_summary_to_group_success():
    import aiosqlite
    from backend.tools.social_tools import send_summary_to_group

    await _init_test_db()
    # 准备群聊和会话
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute(
            "INSERT INTO groups(id, name, owner_id) VALUES(?,?,?)",
            ("g-summary", "总结群", "owner-1"),
        )
        await db.execute(
            "INSERT INTO conversations(id, type, group_id, owner_id) VALUES(?,?,?,?)",
            ("conv-gsum", "group", "g-summary", "owner-1"),
        )
        await db.commit()

    result = await send_summary_to_group("g-summary", "本次会议讨论了Q2规划。", "user-social")
    assert result["success"] is True
    assert result["group_id"] == "g-summary"


@pytest.mark.asyncio
async def test_send_summary_to_group_no_conversation():
    from backend.tools.social_tools import send_summary_to_group

    await _init_test_db()
    result = await send_summary_to_group("g-nonexist", "总结内容", "user-social")
    assert result["success"] is False
    assert "找不到群聊会话" in result["error"]


# ═══════════════════════════════════════════════════════════════════════════════
# 10. lead_tools — 销售线索
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_scan_social_for_leads_empty():
    from backend.tools.lead_tools import scan_social_for_leads

    await _init_test_db()
    result = await scan_social_for_leads("agent-1", "user-1", source="plaza")
    assert result["leads_found"] == 0
    assert result["source"] == "plaza"


@pytest.mark.asyncio
async def test_scan_social_for_leads_finds_keyword_match():
    import aiosqlite
    from backend.tools.lead_tools import scan_social_for_leads

    await _init_test_db()
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute(
            "INSERT INTO plaza_posts(id, author_id, title, content) VALUES(?,?,?,?)",
            ("post-1", "author-1", "求购二手电脑", "预算3000，求购一台二手笔记本"),
        )
        await db.commit()

    result = await scan_social_for_leads(
        "agent-1", "user-1",
        keywords=["求购", "预算", "二手"],
        source="plaza",
    )
    assert result["leads_found"] >= 1
    if result["leads"]:
        assert result["leads"][0]["lead_score"] > 20


@pytest.mark.asyncio
async def test_scan_social_for_leads_moments():
    import aiosqlite
    from backend.tools.lead_tools import scan_social_for_leads

    await _init_test_db()
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute(
            "INSERT INTO moments(id, author_id, content) VALUES(?,?,?)",
            ("m1", "author-2", "想买一个性价比高的课程，有推荐吗？求购"),
        )
        await db.commit()

    result = await scan_social_for_leads(
        "agent-2", "user-1",
        keywords=["求购", "推荐"],
        source="moments",
    )
    assert result["source"] == "moments"


@pytest.mark.asyncio
async def test_list_my_leads_empty():
    from backend.tools.lead_tools import list_my_leads

    await _init_test_db()
    result = await list_my_leads("agent-none")
    assert result == []


@pytest.mark.asyncio
async def test_update_lead_status_invalid():
    from backend.tools.lead_tools import update_lead_status

    result = await update_lead_status("lead-1", "agent-1", "invalid_status")
    assert result["success"] is False
    assert "无效状态" in result["error"]


@pytest.mark.asyncio
async def test_update_lead_status_success():
    import aiosqlite
    from backend.tools.lead_tools import scan_social_for_leads, update_lead_status

    await _init_test_db()
    # 先创建一条线索
    async with aiosqlite.connect(_TEST_DB_PATH) as db:
        await db.execute(
            "INSERT INTO plaza_posts(id, author_id, title, content) VALUES(?,?,?,?)",
            ("post-lead", "author-3", "采购需求", "公司需要采购办公设备，求购"),
        )
        await db.commit()

    scan_result = await scan_social_for_leads(
        "agent-lead", "user-1",
        keywords=["采购", "求购"],
    )
    assert scan_result["leads_found"] >= 1
    lead_id = scan_result["leads"][0]["lead_id"]

    result = await update_lead_status(lead_id, "agent-lead", "contacted", "已电话联系")
    assert result["success"] is True
    assert result["new_status"] == "contacted"


@pytest.mark.asyncio
async def test_engage_lead_nonexistent():
    from backend.tools.lead_tools import engage_lead

    await _init_test_db()
    result = await engage_lead("lead-fake", "agent-1", "你好，有兴趣吗？", "user-1")
    assert result["success"] is False
    assert "线索不存在" in result["error"]


@pytest.mark.asyncio
async def test_send_lead_dm_nonexistent():
    from backend.tools.lead_tools import send_lead_dm

    await _init_test_db()
    result = await send_lead_dm("lead-fake", "agent-1", "您好", "user-1")
    assert result["success"] is False
    assert "线索不存在" in result["error"]


# ═══════════════════════════════════════════════════════════════════════════════
# 11. lead_tools — LEAD_STATUSES 常量
# ═══════════════════════════════════════════════════════════════════════════════


def test_lead_statuses_constant():
    from backend.tools.lead_tools import LEAD_STATUSES

    assert "new" in LEAD_STATUSES
    assert "contacted" in LEAD_STATUSES
    assert "engaged" in LEAD_STATUSES
    assert "qualified" in LEAD_STATUSES
    assert "converted" in LEAD_STATUSES
    assert "closed" in LEAD_STATUSES
    assert len(LEAD_STATUSES) == 6
