"""文本分块：固定大小 + 重叠，适合 FAQ/SOP/政策类文档。"""

from ..config import settings


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """
    按字符数分块（中文 1 字符 ≈ 1 token，英文按单词估算）。
    返回 chunk 字符串列表。
    """
    size = chunk_size if chunk_size is not None else settings.KB_CHUNK_SIZE
    ovlp = overlap if overlap is not None else settings.KB_CHUNK_OVERLAP
    step = max(size - ovlp, 1)

    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += step

    return chunks
