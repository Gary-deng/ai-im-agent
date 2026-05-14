"""知识库管道单元测试：chunker / embedder / document_parser / pipeline。

使用临时文件测试解析路径，Mock embedding 测试完整流水线。
"""

from __future__ import annotations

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
    """隔离数据库，防止污染 data/app.db。"""
    global _TEST_DB_PATH
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_kb_")
    os.close(fd)
    _TEST_DB_PATH = path
    stores = [
        "backend.memory.db",
        "backend.memory.kb_store",
        "backend.memory.conversation_store",
        "backend.memory.session_store",
        "backend.memory.user_profile_store",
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
# 1. chunker — 文本分块
# ═══════════════════════════════════════════════════════════════════════════════


def test_chunk_text_basic():
    from backend.kb.chunker import chunk_text

    chunks = chunk_text("ABCDEFGHIJ", chunk_size=4, overlap=0)
    assert chunks == ["ABCD", "EFGH", "IJ"]


def test_chunk_text_with_overlap():
    from backend.kb.chunker import chunk_text

    chunks = chunk_text("ABCDEFGHIJ", chunk_size=4, overlap=2)
    # step = 4-2 = 2
    # [0:4]=ABCD, [2:6]=CDEF, [4:8]=EFGH, [6:10]=GHIJ, [8:12]=IJ
    assert len(chunks) >= 4
    assert "ABCD" in chunks
    assert "GHIJ" in chunks


def test_chunk_text_empty():
    from backend.kb.chunker import chunk_text
    assert chunk_text("") == []


def test_chunk_text_single():
    from backend.kb.chunker import chunk_text
    assert chunk_text("Hi", chunk_size=10, overlap=0) == ["Hi"]


def test_chunk_text_uses_settings_defaults(monkeypatch):
    monkeypatch.setattr("backend.kb.chunker.settings.KB_CHUNK_SIZE", 100)
    monkeypatch.setattr("backend.kb.chunker.settings.KB_CHUNK_OVERLAP", 10)
    from backend.kb.chunker import chunk_text

    text = "X" * 250
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    # 不指定参数时使用 settings 默认值
    assert all(len(c) <= 100 for c in chunks)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. embedder — Embedding 生成
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_embed_texts_mock_mode(monkeypatch):
    monkeypatch.setattr("backend.kb.embedder.has_real_llm", lambda: False)
    from backend.kb.embedder import embed_texts

    vecs = await embed_texts(["hello", "world"])
    assert len(vecs) == 2
    assert len(vecs[0]) == 128
    # 相同文本应产生相同向量
    vecs2 = await embed_texts(["hello"])
    assert vecs[0] == pytest.approx(vecs2[0], abs=1e-6)


@pytest.mark.asyncio
async def test_embed_texts_empty():
    from backend.kb.embedder import embed_texts
    assert await embed_texts([]) == []


def test_cosine_similarity_identical():
    from backend.kb.embedder import cosine_similarity
    assert cosine_similarity([1, 0, 0], [1, 0, 0]) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal():
    from backend.kb.embedder import cosine_similarity
    assert cosine_similarity([1, 0, 0], [0, 1, 0]) == pytest.approx(0.0, abs=1e-6)


def test_cosine_similarity_opposite():
    from backend.kb.embedder import cosine_similarity
    assert cosine_similarity([1, 0], [-1, 0]) == pytest.approx(-1.0)


def test_cosine_similarity_empty():
    from backend.kb.embedder import cosine_similarity
    assert cosine_similarity([], [1, 2]) == 0.0


def test_cosine_similarity_mismatched_lengths():
    from backend.kb.embedder import cosine_similarity
    assert cosine_similarity([1, 2], [1, 2, 3]) == 0.0


def test_mock_embedding_deterministic():
    from backend.kb.embedder import _mock_embedding

    v1 = _mock_embedding("test text")
    v2 = _mock_embedding("test text")
    assert v1 == v2
    assert len(v1) == 128
    # 归一化后模长 ≈ 1.0
    import math
    norm = math.sqrt(sum(x * x for x in v1))
    assert norm == pytest.approx(1.0, abs=1e-6)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. document_parser — 文档解析
# ═══════════════════════════════════════════════════════════════════════════════


def test_parse_txt_file():
    from backend.kb.document_parser import parse_document

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write("这是测试文档内容。\n第二行。")
        tmp_path = f.name

    try:
        text = parse_document(tmp_path, "txt")
        assert "测试文档" in text
        assert "第二行" in text
    finally:
        os.unlink(tmp_path)


def test_parse_md_file():
    from backend.kb.document_parser import parse_document

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".md", delete=False, encoding="utf-8"
    ) as f:
        f.write("# 标题\n\n正文内容。")
        tmp_path = f.name

    try:
        text = parse_document(tmp_path, "md")
        assert "# 标题" in text
        assert "正文内容" in text
    finally:
        os.unlink(tmp_path)


def test_parse_unsupported_type():
    from backend.kb.document_parser import parse_document

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".xyz", delete=False, encoding="utf-8"
    ) as f:
        f.write("dummy")
        tmp_path = f.name

    try:
        with pytest.raises(ValueError, match="不支持的文件类型"):
            parse_document(tmp_path, "xyz")
    finally:
        os.unlink(tmp_path)


# ═══════════════════════════════════════════════════════════════════════════════
# 4. pipeline — 索引流水线
# ═══════════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_index_document_txt(monkeypatch):
    """完整流水线：上传 txt → 解析 → 分块 → embedding → 存储。"""
    from backend.memory.kb_store import KbStore

    await _init_test_db()

    # 准备文档
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write("这是第一段测试内容。\n\n第二段不同的内容在这里。\n\n第三段，继续测试。")
        tmp_path = f.name

    try:
        kb = await KbStore.create_kb("owner-pipe", "Pipeline KB")
        doc = await KbStore.add_document(kb["id"], "test.txt", "txt", tmp_path)

        # 强制 mock embedding 以避免依赖真实 API
        monkeypatch.setattr("backend.kb.pipeline.embed_texts", _mock_embed_texts)

        from backend.kb.pipeline import index_document
        await index_document(doc["id"])

        # 验证文档状态
        fetched = await KbStore.get_document(doc["id"])
        assert fetched["status"] == "ready"
        assert fetched["chunk_count"] >= 1

        # 验证 chunk 已写入
        chunks = await KbStore.get_chunks_for_kb(kb["id"])
        assert len(chunks) >= 1
        for c in chunks:
            assert c["content"]
            assert c["embedding"]
    finally:
        os.unlink(tmp_path)


@pytest.mark.asyncio
async def test_index_document_empty_content(monkeypatch):
    """空文档应标记为 failed。"""
    from backend.memory.kb_store import KbStore

    await _init_test_db()

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write("   \n  ")  # 空白内容
        tmp_path = f.name

    try:
        kb = await KbStore.create_kb("owner-empty", "Empty KB")
        doc = await KbStore.add_document(kb["id"], "empty.txt", "txt", tmp_path)

        monkeypatch.setattr("backend.kb.pipeline.embed_texts", _mock_embed_texts)
        from backend.kb.pipeline import index_document

        await index_document(doc["id"])

        fetched = await KbStore.get_document(doc["id"])
        assert fetched["status"] == "failed"
        assert "内容为空" in (fetched.get("error_msg") or "")
    finally:
        os.unlink(tmp_path)


async def _mock_embed_texts(texts: list[str]) -> list[list[float]]:
    """测试用 mock embedding：固定维度 3，基于文本长度区分。"""
    vecs = []
    for t in texts:
        seed = len(t) % 10
        vecs.append([float(seed), float((seed + 1) % 10), float((seed + 2) % 10)])
    return vecs
