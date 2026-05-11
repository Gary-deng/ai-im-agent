"""知识库索引 Pipeline：解析 → 分块 → Embedding → 存储。"""

import asyncio
import uuid

from .document_parser import parse_document
from .chunker import chunk_text
from .embedder import embed_texts
from ..memory.kb_store import KbStore


async def index_document(doc_id: str) -> None:
    """
    异步索引一个文档。状态流转：pending → parsing → chunking → embedding → ready / failed。
    """
    doc = await KbStore.get_document(doc_id)
    if not doc:
        return

    try:
        # 1. 解析
        await KbStore.set_doc_status(doc_id, "parsing")
        raw_text = parse_document(doc["file_url"], doc["file_type"])

        # 2. 分块
        await KbStore.set_doc_status(doc_id, "chunking")
        chunks = chunk_text(raw_text)
        if not chunks:
            await KbStore.set_doc_status(doc_id, "failed", error_msg="文档内容为空，无法分块")
            return

        # 3. Embedding（批次处理，避免超出 API 限额）
        await KbStore.set_doc_status(doc_id, "embedding")
        batch_size = 50
        all_embeddings: list[list[float]] = []
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            vecs = await embed_texts(batch)
            all_embeddings.extend(vecs)
            await asyncio.sleep(0)  # 让出控制权，避免阻塞事件循环

        # 4. 存储 chunks
        chunk_records = [
            {
                "id": str(uuid.uuid4()),
                "doc_id": doc_id,
                "kb_id": doc["kb_id"],
                "chunk_index": i,
                "content": chunks[i],
                "token_count": len(chunks[i]),
                "embedding": all_embeddings[i],
            }
            for i in range(len(chunks))
        ]
        await KbStore.save_chunks(chunk_records)

        # 5. 标记完成
        await KbStore.set_doc_status(doc_id, "ready", chunk_count=len(chunks))

    except Exception as e:
        await KbStore.set_doc_status(doc_id, "failed", error_msg=str(e)[:500])
