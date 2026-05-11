"""Embedding 生成，支持 OpenAI API 和本地 mock（无 API Key 时）。"""

import math
import hashlib

from ..config import settings
from ..llm_client import get_client, has_real_llm


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量生成 embedding 向量。无 API Key 时返回基于哈希的伪向量（仅供开发调试）。"""
    if not texts:
        return []

    if has_real_llm():
        client = get_client()
        resp = await client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=texts,
        )
        return [item.embedding for item in resp.data]

    # 无 API Key：生成伪向量用于本地开发（不具备语义意义）
    return [_mock_embedding(t) for t in texts]


def _mock_embedding(text: str, dim: int = 128) -> list[float]:
    """基于文本哈希生成固定维度的单位向量，保证同文本相同向量。"""
    seed = int(hashlib.md5(text.encode()).hexdigest(), 16)
    import random
    rng = random.Random(seed)
    vec = [rng.gauss(0, 1) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """计算余弦相似度。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    return dot / (norm_a * norm_b + 1e-10)
