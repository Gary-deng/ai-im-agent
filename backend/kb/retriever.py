"""向量检索：基于 SQLite 存储的 embedding，使用余弦相似度检索。"""

from .embedder import embed_texts, cosine_similarity
from ..memory.kb_store import KbStore


async def search(
    kb_ids: list[str],
    query: str,
    top_k: int = 3,
) -> list[dict]:
    """
    跨多个知识库检索，返回最相关的 top_k 个文本块。
    每个结果格式：{ content, source, chunk_index, score }
    """
    if not kb_ids or not query.strip():
        return []

    # 生成 query 向量
    query_vec = (await embed_texts([query]))[0]

    # 收集所有知识库的 chunks
    all_chunks: list[dict] = []
    for kb_id in kb_ids:
        chunks = await KbStore.get_chunks_for_kb(kb_id)
        all_chunks.extend(chunks)

    if not all_chunks:
        return []

    # 计算相似度（跳过没有 embedding 的 chunk）
    scored = []
    for chunk in all_chunks:
        emb = chunk.get("embedding", [])
        if not emb:
            continue
        score = cosine_similarity(query_vec, emb)
        scored.append({
            "content": chunk["content"],
            "source": f"doc:{chunk['doc_id']}",
            "chunk_index": chunk["chunk_index"],
            "score": score,
        })

    # 按相似度降序，取 top_k
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
