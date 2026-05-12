"""向量检索：NumPy 矩阵化 cosine + 按 kb_id 的内存缓存。

设计要点：
- 一次性把每个 kb_id 的所有 chunk embedding 装入 numpy 矩阵并缓存。
- 缓存 key 是 (kb_id, chunk_count)：当 KB 新增/删除文档导致 chunk_count 变化时自动失效。
- 检索时只做一次 (matrix @ query) + norm 归一，速度比 Python 列表快 1-2 个数量级。
- 不引入 chroma/sqlite-vss 等外部依赖，零迁移成本。
"""

from __future__ import annotations

from typing import Sequence

import aiosqlite
import numpy as np

from .embedder import embed_texts
from ..memory.db import DB_PATH
from ..memory.kb_store import KbStore


# kb_id -> {"count": int, "matrix": np.ndarray, "meta": list[dict]}
_KB_CACHE: dict[str, dict] = {}


async def _count_chunks(kb_id: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM kb_chunks WHERE kb_id = ?", (kb_id,)
        )
        row = await cur.fetchone()
    return int(row[0]) if row else 0


async def _load_kb_into_cache(kb_id: str) -> dict | None:
    """加载并缓存一个 kb_id 的所有 chunk embedding。返回缓存条目，无 chunk 则返回 None。"""
    chunks = await KbStore.get_chunks_for_kb(kb_id)
    vectors: list[list[float]] = []
    meta: list[dict] = []
    for c in chunks:
        emb = c.get("embedding")
        if not emb:
            continue
        vectors.append(emb)
        meta.append(
            {
                "content": c["content"],
                "source": f"doc:{c['doc_id']}",
                "chunk_index": c["chunk_index"],
            }
        )
    if not vectors:
        _KB_CACHE.pop(kb_id, None)
        return None
    matrix = np.asarray(vectors, dtype=np.float32)
    # 预归一化，省去后续每次 norm 计算
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms
    entry = {"count": len(chunks), "matrix": matrix, "meta": meta}
    _KB_CACHE[kb_id] = entry
    return entry


async def _get_cached_or_load(kb_id: str) -> dict | None:
    """命中且新鲜则直接返回；缓存陈旧或缺失则重新加载。"""
    current_count = await _count_chunks(kb_id)
    if current_count == 0:
        _KB_CACHE.pop(kb_id, None)
        return None
    cached = _KB_CACHE.get(kb_id)
    if cached and cached["count"] == current_count:
        return cached
    return await _load_kb_into_cache(kb_id)


async def search(
    kb_ids: Sequence[str],
    query: str,
    top_k: int = 3,
) -> list[dict]:
    """跨多个 kb 检索，返回 top_k 个最相关的 chunk。

    每个结果：{ content, source, chunk_index, score }
    """
    if not kb_ids or not query or not query.strip():
        return []

    query_vec_raw = (await embed_texts([query]))[0]
    if not query_vec_raw:
        return []
    query_vec = np.asarray(query_vec_raw, dtype=np.float32)
    qnorm = float(np.linalg.norm(query_vec)) or 1.0
    query_vec = query_vec / qnorm

    all_scores: list[tuple[float, dict]] = []
    for kb_id in kb_ids:
        entry = await _get_cached_or_load(kb_id)
        if not entry:
            continue
        matrix: np.ndarray = entry["matrix"]
        meta: list[dict] = entry["meta"]
        # query 和 matrix 都已归一化 → 点积即 cosine
        scores = matrix @ query_vec
        # 用 argpartition 拿前 top_k，避免对长向量做完整排序
        k = min(top_k, scores.shape[0])
        if k <= 0:
            continue
        idx = np.argpartition(-scores, k - 1)[:k] if scores.shape[0] > k else np.arange(scores.shape[0])
        for i in idx:
            all_scores.append((float(scores[i]), meta[i]))

    all_scores.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {**meta, "score": score}
        for score, meta in all_scores[:top_k]
    ]


def invalidate_cache(kb_id: str | None = None) -> None:
    """KB 新增/删除文档后调用，让下次检索重新加载。"""
    if kb_id is None:
        _KB_CACHE.clear()
    else:
        _KB_CACHE.pop(kb_id, None)
