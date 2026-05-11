import json
import uuid
from datetime import datetime, timezone

import aiosqlite

from .db import DB_PATH


class KbStore:
    # ── Knowledge Base ──────────────────────────────────────────────────
    @staticmethod
    async def create_kb(owner_id: str, name: str, description: str = "") -> dict:
        kb_id = str(uuid.uuid4())
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO knowledge_bases (id, owner_id, name, description) VALUES (?,?,?,?)",
                (kb_id, owner_id, name, description),
            )
            await db.commit()
        return {"id": kb_id, "owner_id": owner_id, "name": name, "description": description}

    @staticmethod
    async def list_kbs(owner_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM knowledge_bases WHERE owner_id = ? ORDER BY created_at DESC",
                (owner_id,),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    async def get_kb(kb_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM knowledge_bases WHERE id = ?", (kb_id,)) as cur:
                row = await cur.fetchone()
        return dict(row) if row else None

    # ── Documents ────────────────────────────────────────────────────────
    @staticmethod
    async def add_document(
        kb_id: str, filename: str, file_type: str,
        file_url: str, file_size_bytes: int = 0,
    ) -> dict:
        doc_id = str(uuid.uuid4())
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO kb_documents
                   (id, kb_id, filename, file_type, file_url, file_size_bytes, status)
                   VALUES (?,?,?,?,?,?,?)""",
                (doc_id, kb_id, filename, file_type, file_url, file_size_bytes, "pending"),
            )
            await db.commit()
        return {"id": doc_id, "kb_id": kb_id, "filename": filename, "status": "pending"}

    @staticmethod
    async def set_doc_status(
        doc_id: str, status: str,
        chunk_count: int | None = None, error_msg: str | None = None,
    ) -> None:
        fields = ["status = ?"]
        values: list = [status]
        if chunk_count is not None:
            fields.append("chunk_count = ?")
            values.append(chunk_count)
        if error_msg is not None:
            fields.append("error_msg = ?")
            values.append(error_msg)
        if status == "ready":
            fields.append("indexed_at = ?")
            values.append(datetime.now(timezone.utc).isoformat())
        values.append(doc_id)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                f"UPDATE kb_documents SET {', '.join(fields)} WHERE id = ?", values
            )
            await db.commit()

    @staticmethod
    async def list_documents(kb_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM kb_documents WHERE kb_id = ? ORDER BY created_at DESC",
                (kb_id,),
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    async def get_document(doc_id: str) -> dict | None:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM kb_documents WHERE id = ?", (doc_id,)) as cur:
                row = await cur.fetchone()
        return dict(row) if row else None

    # ── Chunks ───────────────────────────────────────────────────────────
    @staticmethod
    async def save_chunks(chunks: list[dict]) -> None:
        """批量写入文本块（每条含 id, doc_id, kb_id, chunk_index, content, embedding）。"""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.executemany(
                """INSERT OR REPLACE INTO kb_chunks
                   (id, doc_id, kb_id, chunk_index, content, token_count, embedding)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        c["id"], c["doc_id"], c["kb_id"],
                        c["chunk_index"], c["content"],
                        c.get("token_count", 0),
                        json.dumps(c.get("embedding", []), ensure_ascii=False),
                    )
                    for c in chunks
                ],
            )
            await db.commit()

    @staticmethod
    async def get_chunks_for_kb(kb_id: str) -> list[dict]:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM kb_chunks WHERE kb_id = ?", (kb_id,)
            ) as cur:
                rows = await cur.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["embedding"] = json.loads(d.get("embedding") or "[]")
            result.append(d)
        return result

    @staticmethod
    async def delete_document(doc_id: str) -> None:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM kb_chunks WHERE doc_id = ?", (doc_id,))
            await db.execute("DELETE FROM kb_documents WHERE id = ?", (doc_id,))
            await db.commit()
