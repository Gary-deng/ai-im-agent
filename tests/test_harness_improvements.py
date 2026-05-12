"""3/4/5/6 号 Harness 改进的契约测试。

- 3 号：build_context_with_summary 的滚动摘要行为
- 4 号：build_user_profile_block 的画像注入
- 5 号：retriever.search 的 NumPy 路径返回 top_k 排序正确
- 6 号：_reply_contains_citation 的引用关键词检测
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio


# 让 backend 用一个临时 SQLite 数据库，避免污染本地 data/app.db
@pytest.fixture(autouse=True, scope="session")
def _isolated_db(tmp_path_factory):
    db_dir = tmp_path_factory.mktemp("aitest")
    os.environ["AIIM_DB_PATH"] = str(db_dir / "test.db")  # 仅做占位；真实路径由 backend.memory.db 控制
    yield


# ─────────────────────────────────────────────────────────────────────────────
# 4 号：用户画像注入
# ─────────────────────────────────────────────────────────────────────────────


def test_user_profile_block_with_full_profile() -> None:
    from backend.harness.agent_loop import build_user_profile_block

    block = build_user_profile_block({
        "language_preference": "en",
        "communication_style": "formal",
        "keywords": ["python", "fastapi", "rag"],
    })
    assert "语言偏好：en" in block
    assert "沟通风格：formal" in block
    assert "python" in block and "rag" in block
    assert block.startswith("\n\n【用户画像")


def test_user_profile_block_empty_returns_empty() -> None:
    from backend.harness.agent_loop import build_user_profile_block

    assert build_user_profile_block({}) == ""
    assert build_user_profile_block(None) == ""


def test_user_profile_block_default_fallbacks() -> None:
    from backend.harness.agent_loop import build_user_profile_block

    # 部分字段缺失时使用默认值
    block = build_user_profile_block({"language_preference": "zh"})
    assert "语言偏好：zh" in block
    assert "沟通风格：casual" in block


# ─────────────────────────────────────────────────────────────────────────────
# 6 号：知识库引用关键词检测
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("text", [
    "根据知识库，本产品支持 X。",
    "文档显示这一项默认开启。",
    "来源：产品手册第 3.2 节。",
    "[doc:abc-123] 详见此段。",
    "[chunk_2] 引用见此。",
    "依据：合同第 5 条。",
    "参考资料：FAQ 2024-09。",
])
def test_citation_markers_detected(text: str) -> None:
    from backend.harness.agent_loop import _reply_contains_citation

    assert _reply_contains_citation(text), f"应识别为带引用：{text}"


@pytest.mark.parametrize("text", [
    "好的，我帮你处理。",
    "这是一段普通回复，没有引用。",
    "",
])
def test_no_citation_text(text: str) -> None:
    from backend.harness.agent_loop import _reply_contains_citation

    assert not _reply_contains_citation(text)


# ─────────────────────────────────────────────────────────────────────────────
# 5 号：retriever 的 NumPy 路径排序契约
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_retriever_search_returns_topk_sorted(monkeypatch) -> None:
    """构造一个 mock KB，验证 search 按 cosine 分降序返回 top_k。"""
    from backend.kb import retriever

    # 准备 fake 数据：3 个 chunk，向量越接近 query 越靠前
    # 注意：归一化后向量方向决定 cosine，所以这里给出方向相异的 chunk 向量
    fake_chunks_by_kb = {
        "kb-a": [
            {"content": "low score", "doc_id": "d1", "chunk_index": 0, "embedding": [0.0, 0.0, 1.0]},
            {"content": "best match", "doc_id": "d1", "chunk_index": 1, "embedding": [1.0, 0.0, 0.0]},
            {"content": "mid match", "doc_id": "d2", "chunk_index": 0, "embedding": [0.6, 0.4, 0.0]},
        ],
        "kb-b": [
            {"content": "other", "doc_id": "d3", "chunk_index": 0, "embedding": [0.0, 1.0, 0.0]},
        ],
    }

    async def fake_get_chunks_for_kb(kb_id: str):
        return list(fake_chunks_by_kb.get(kb_id, []))

    async def fake_count_chunks(kb_id: str) -> int:
        return len(fake_chunks_by_kb.get(kb_id, []))

    async def fake_embed(texts):
        return [[1.0, 0.0, 0.0]]  # query 向量与 "best match" 对齐

    monkeypatch.setattr(retriever.KbStore, "get_chunks_for_kb", staticmethod(fake_get_chunks_for_kb))
    monkeypatch.setattr(retriever, "_count_chunks", fake_count_chunks)
    monkeypatch.setattr(retriever, "embed_texts", fake_embed)
    retriever.invalidate_cache()

    results = await retriever.search(["kb-a", "kb-b"], "anything", top_k=3)
    assert len(results) == 3
    # 第一名应该是 "best match"，第二名是 "mid match"
    assert results[0]["content"] == "best match"
    assert results[1]["content"] == "mid match"
    # score 递减
    assert results[0]["score"] >= results[1]["score"] >= results[2]["score"]


@pytest.mark.asyncio
async def test_retriever_cache_invalidates_on_count_change(monkeypatch) -> None:
    """当 KB chunk_count 变化时，缓存应自动失效并重新加载。"""
    from backend.kb import retriever

    state = {"chunks": [
        {"content": "v1", "doc_id": "d1", "chunk_index": 0, "embedding": [1.0, 0.0]},
    ]}

    async def fake_get_chunks_for_kb(kb_id: str):
        return list(state["chunks"])

    async def fake_count_chunks(kb_id: str) -> int:
        return len(state["chunks"])

    async def fake_embed(texts):
        return [[1.0, 0.0]]

    monkeypatch.setattr(retriever.KbStore, "get_chunks_for_kb", staticmethod(fake_get_chunks_for_kb))
    monkeypatch.setattr(retriever, "_count_chunks", fake_count_chunks)
    monkeypatch.setattr(retriever, "embed_texts", fake_embed)
    retriever.invalidate_cache()

    r1 = await retriever.search(["kb-x"], "q", top_k=1)
    assert r1[0]["content"] == "v1"

    # 模拟 KB 新增一个 chunk
    state["chunks"].append({
        "content": "v2-newer-and-better",
        "doc_id": "d2",
        "chunk_index": 0,
        "embedding": [1.0, 0.0],
    })
    r2 = await retriever.search(["kb-x"], "q", top_k=2)
    assert len(r2) == 2, "chunk_count 增加后缓存应失效，能取到新 chunk"


@pytest.mark.asyncio
async def test_retriever_empty_kb_returns_empty(monkeypatch) -> None:
    from backend.kb import retriever

    async def empty_chunks(kb_id: str):
        return []

    async def zero_count(kb_id: str) -> int:
        return 0

    async def fake_embed(texts):
        return [[1.0, 0.0]]

    monkeypatch.setattr(retriever.KbStore, "get_chunks_for_kb", staticmethod(empty_chunks))
    monkeypatch.setattr(retriever, "_count_chunks", zero_count)
    monkeypatch.setattr(retriever, "embed_texts", fake_embed)
    retriever.invalidate_cache()

    assert await retriever.search(["kb-empty"], "q") == []


@pytest.mark.asyncio
async def test_retriever_handles_empty_query() -> None:
    from backend.kb import retriever

    assert await retriever.search(["any"], "") == []
    assert await retriever.search(["any"], "   ") == []
    assert await retriever.search([], "q") == []


# ─────────────────────────────────────────────────────────────────────────────
# 3 号：滚动摘要
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_build_context_no_summary_when_short(monkeypatch) -> None:
    """消息数 ≤ summary_after 时不应触发 LLM 摘要。"""
    from backend.harness import memory_compactor as mc

    async def fake_get_recent(session_id, limit, conversation_id=None):
        return [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "嗨"},
        ]

    async def fake_count(conv_id: str) -> int:
        return 2

    summarize_called = {"n": 0}

    async def fake_summarize(text: str) -> str:
        summarize_called["n"] += 1
        return "should not be called"

    monkeypatch.setattr(mc.ConversationStore, "get_recent", staticmethod(fake_get_recent))
    monkeypatch.setattr(mc, "_count_messages", fake_count)
    mc._set_summarizer(fake_summarize)
    mc.reset_cache_for_tests()

    ctx = await mc.build_context_with_summary(
        session_id="s1", recent_limit=8, summary_after=20
    )
    assert "user: 你好" in ctx
    assert "[早期对话摘要]" not in ctx
    assert summarize_called["n"] == 0


@pytest.mark.asyncio
async def test_build_context_with_summary_when_long(monkeypatch) -> None:
    """消息数 > summary_after 时应在 context 顶部加上摘要段。"""
    from backend.harness import memory_compactor as mc

    async def fake_get_recent(session_id, limit, conversation_id=None):
        return [{"role": "user", "content": "最近消息"}]

    async def fake_get_by_conv(conv_id, limit, offset):
        # 模拟 12 条较早消息（offset=8 之后的部分）
        return [
            {"role": "user", "content": f"老消息 {i}"}
            for i in range(12)
        ]

    async def fake_count(conv_id: str) -> int:
        return 30  # 总共 30 条 > summary_after=20

    async def fake_summarize(text: str) -> str:
        return "用户在询问退货流程，已确认订单号。"

    monkeypatch.setattr(mc.ConversationStore, "get_recent", staticmethod(fake_get_recent))
    monkeypatch.setattr(
        mc.ConversationStore, "get_by_conversation", staticmethod(fake_get_by_conv)
    )
    monkeypatch.setattr(mc, "_count_messages", fake_count)
    mc._set_summarizer(fake_summarize)
    mc.reset_cache_for_tests()

    ctx = await mc.build_context_with_summary(
        session_id="conv-x", recent_limit=8, summary_after=20
    )
    assert "[早期对话摘要]" in ctx
    assert "退货流程" in ctx
    assert "user: 最近消息" in ctx


@pytest.mark.asyncio
async def test_summary_cache_reuse(monkeypatch) -> None:
    """少量新消息进入后，摘要应复用缓存，不再调用 LLM。"""
    from backend.harness import memory_compactor as mc

    async def fake_get_recent(session_id, limit, conversation_id=None):
        return [{"role": "user", "content": "新一句"}]

    async def fake_get_by_conv(conv_id, limit, offset):
        return [{"role": "user", "content": f"old-{i}"} for i in range(20)]

    state = {"count": 28}

    async def fake_count(conv_id: str) -> int:
        return state["count"]

    summarize_called = {"n": 0}

    async def fake_summarize(text: str) -> str:
        summarize_called["n"] += 1
        return "缓存摘要"

    monkeypatch.setattr(mc.ConversationStore, "get_recent", staticmethod(fake_get_recent))
    monkeypatch.setattr(
        mc.ConversationStore, "get_by_conversation", staticmethod(fake_get_by_conv)
    )
    monkeypatch.setattr(mc, "_count_messages", fake_count)
    mc._set_summarizer(fake_summarize)
    mc.reset_cache_for_tests()

    await mc.build_context_with_summary(session_id="conv-y", summary_after=20)
    assert summarize_called["n"] == 1
    # 紧接着再调一次（消息数没变多），应该复用缓存
    await mc.build_context_with_summary(session_id="conv-y", summary_after=20)
    assert summarize_called["n"] == 1, "摘要应复用缓存，不应再次调用 LLM"
