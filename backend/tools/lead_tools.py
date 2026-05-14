"""
销售 Agent 线索挖掘与私域跟进工具。

提供：
  - scan_social_for_leads: 扫描广场/朋友圈，LLM 分析识别潜在线索
  - list_my_leads: 查看当前 Agent 的线索列表
  - engage_lead: 在帖子下评论互动（需审批）
  - send_lead_dm: 向线索发送私聊消息（需审批）
  - update_lead_status: 更新线索状态和跟进笔记
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import aiosqlite

from ..memory.db import DB_PATH


# ── 线索状态机 ────────────────────────────────────────────────────────────────
LEAD_STATUSES = ["new", "contacted", "engaged", "qualified", "converted", "closed"]


async def _ensure_lead_source_column():
    """确保 plaza_leads 表有 source 字段（兼容旧表）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("PRAGMA table_info(plaza_leads)")
        cols = [row[1] for row in await cur.fetchall()]
        if "source" not in cols:
            await db.execute("ALTER TABLE plaza_leads ADD COLUMN source TEXT DEFAULT 'plaza'")
            await db.commit()


async def scan_social_for_leads(
    agent_id: str,
    user_id: str,
    keywords: list[str] | None = None,
    source: str = "plaza",
    max_items: int = 10,
) -> dict:
    """
    扫描广场帖子或朋友圈，识别潜在线索。

    参数:
        agent_id: 销售 Agent 的 ID
        user_id: 当前用户 ID（认证用户）
        keywords: 可选关键词过滤（如 ["求购", "咨询", "多少钱", "怎么买"]）
        source: "plaza" 或 "moments"
        max_items: 最多扫描条数

    返回:
        dict: {"leads_found": int, "leads": [...], "source": str}
    """
    await _ensure_lead_source_column()

    # 选表和字段
    if source == "moments":
        table = "moments"
        content_field = "content"
        title_field = "NULL as title"
    else:
        table = "plaza_posts"
        content_field = "content"
        title_field = "title"

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # 构建查询
        if keywords:
            like_clauses = " OR ".join([f"{content_field} LIKE ?" for _ in keywords])
            params = [f"%{kw}%" for kw in keywords] + [max_items]
            cur = await db.execute(
                f"SELECT id, author_id, {title_field}, {content_field}, tags FROM {table} "
                f"WHERE {like_clauses} ORDER BY created_at DESC LIMIT ?",
                params,
            )
        else:
            cur = await db.execute(
                f"SELECT id, author_id, {title_field}, {content_field}, tags FROM {table} "
                f"ORDER BY created_at DESC LIMIT ?",
                (max_items,),
            )
        posts = await cur.fetchall()

    leads_created = []
    for post in posts:
        post_dict = dict(post)
        content = (post_dict.get("content") or "") + (post_dict.get("title") or "")

        # 基础评分：关键词命中数 × 15
        base_score = 0
        if keywords:
            base_score = sum(
                1 for kw in keywords if kw.lower() in content.lower()
            ) * 15

        # 意图信号加分
        intent_signals = {
            "求购": 30, "想买": 30, "多少钱": 25, "怎么买": 25, "价格": 20,
            "咨询": 20, "推荐": 15, "对比": 15, "哪个好": 20,
            "需要": 20, "联系方式": 25, "私信": 20, "加微信": 30,
            "预算": 20, "采购": 30, "合作": 20, "代理": 25,
            "急": 10, "马上": 10, "尽快": 10,
        }
        for signal, bonus in intent_signals.items():
            if signal in content:
                base_score += bonus

        score = min(base_score, 100)
        if score < 10:
            continue  # 分数太低，跳过

        # 避免重复
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT id FROM plaza_leads WHERE post_id=? AND agent_id=? AND source=?",
                (post_dict["id"], agent_id, source),
            )
            if await cur.fetchone():
                continue

            lead_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            await db.execute(
                """INSERT INTO plaza_leads
                   (id, post_id, agent_id, user_id, lead_score, tags, status, notes, source, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    lead_id,
                    post_dict["id"],
                    agent_id,
                    post_dict["author_id"],
                    score,
                    post_dict.get("tags") or "[]",
                    "new",
                    json.dumps({"keywords_matched": keywords or [], "score_breakdown": f"base={base_score}"}, ensure_ascii=False),
                    source,
                    now,
                ),
            )
            await db.commit()

        leads_created.append({
            "lead_id": lead_id,
            "post_id": post_dict["id"],
            "title": post_dict.get("title", ""),
            "content_snippet": content[:80],
            "lead_score": score,
            "author_id": post_dict["author_id"],
            "source": source,
        })

    return {
        "leads_found": len(leads_created),
        "leads": leads_created,
        "source": source,
    }


async def list_my_leads(agent_id: str, status: str | None = None) -> list[dict]:
    """
    列出当前 Agent 的线索。

    参数:
        agent_id: 销售 Agent ID
        status: 可选过滤 (new/contacted/engaged/qualified/converted/closed)
    """
    await _ensure_lead_source_column()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if status:
            cur = await db.execute(
                """SELECT l.*, u.nickname as user_name
                   FROM plaza_leads l
                   LEFT JOIN users u ON u.id=l.user_id
                   WHERE l.agent_id=? AND l.status=?
                   ORDER BY l.lead_score DESC, l.created_at DESC""",
                (agent_id, status),
            )
        else:
            cur = await db.execute(
                """SELECT l.*, u.nickname as user_name
                   FROM plaza_leads l
                   LEFT JOIN users u ON u.id=l.user_id
                   WHERE l.agent_id=?
                   ORDER BY l.lead_score DESC, l.created_at DESC""",
                (agent_id,),
            )
        rows = await cur.fetchall()

    results = []
    for row in rows:
        d = dict(row)
        try:
            d["notes"] = json.loads(d.get("notes") or "{}")
        except (json.JSONDecodeError, TypeError):
            pass
        results.append(d)
    return results


async def update_lead_status(
    lead_id: str,
    agent_id: str,
    new_status: str,
    note: str = "",
) -> dict:
    """
    更新线索状态和跟进笔记。

    状态流转: new → contacted → engaged → qualified → converted (或 closed)
    """
    if new_status not in LEAD_STATUSES:
        return {"success": False, "error": f"无效状态: {new_status}。可选: {', '.join(LEAD_STATUSES)}"}

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # 获取当前线索
        cur = await db.execute(
            "SELECT * FROM plaza_leads WHERE id=? AND agent_id=?",
            (lead_id, agent_id),
        )
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "线索不存在或不属于此 Agent"}

        current = dict(row)
        try:
            existing_notes = json.loads(current.get("notes") or "{}")
        except (json.JSONDecodeError, TypeError):
            existing_notes = {}

        # 追加跟进笔记
        now = datetime.now(timezone.utc).isoformat()
        existing_notes[new_status] = {
            "note": note,
            "timestamp": now,
            "from_status": current.get("status", "new"),
        }

        await db.execute(
            "UPDATE plaza_leads SET status=?, notes=? WHERE id=?",
            (new_status, json.dumps(existing_notes, ensure_ascii=False), lead_id),
        )
        await db.commit()

    return {
        "success": True,
        "lead_id": lead_id,
        "previous_status": current.get("status"),
        "new_status": new_status,
        "note": note,
    }


async def engage_lead(
    lead_id: str,
    agent_id: str,
    comment_text: str,
    user_id: str,
) -> dict:
    """
    在潜在线索的帖子/朋友圈下发表评论互动。

    此工具标记为 require_approval，Agent 先生成评论文案，用户确认后执行。
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # 获取线索信息
        cur = await db.execute(
            "SELECT * FROM plaza_leads WHERE id=? AND agent_id=?",
            (lead_id, agent_id),
        )
        lead = await cur.fetchone()
        if not lead:
            return {"success": False, "error": "线索不存在"}

        lead_dict = dict(lead)
        source = lead_dict.get("source", "plaza")
        post_id = lead_dict["post_id"]

        # 根据来源选择评论区表
        if source == "moments":
            comment_table = "moment_comments"
            target_col = "moment_id"
        else:
            comment_table = "plaza_comments"
            target_col = "post_id"
            # 确保 plaza_comments 表存在
            await db.execute("""
                CREATE TABLE IF NOT EXISTS plaza_comments (
                    id          TEXT PRIMARY KEY,
                    post_id     TEXT NOT NULL,
                    author_id   TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

        # 插入评论
        comment_id = str(uuid.uuid4())
        await db.execute(
            f"INSERT INTO {comment_table}(id, {target_col}, author_id, content) VALUES(?,?,?,?)",
            (comment_id, post_id, user_id, comment_text),
        )
        await db.commit()

        # 更新线索状态为 contacted
        await update_lead_status(lead_id, agent_id, "contacted", f"已评论: {comment_text[:60]}...")

    return {
        "success": True,
        "comment_id": comment_id,
        "lead_id": lead_id,
        "comment_text": comment_text,
        "source": source,
    }


async def send_lead_dm(
    lead_id: str,
    agent_id: str,
    message: str,
    user_id: str,
) -> dict:
    """
    向线索发送私聊消息，建立私域连接。

    此工具标记为 require_approval，Agent 先生成私聊文案，用户确认后执行。
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # 获取线索信息
        cur = await db.execute(
            "SELECT * FROM plaza_leads WHERE id=? AND agent_id=?",
            (lead_id, agent_id),
        )
        lead = await cur.fetchone()
        if not lead:
            return {"success": False, "error": "线索不存在"}

        lead_dict = dict(lead)
        target_user_id = lead_dict["user_id"]

        # 创建或查找私聊会话
        cur = await db.execute(
            """SELECT c.id FROM conversations c
               WHERE c.type='private'
               AND EXISTS(SELECT 1 FROM conversation_participants cp WHERE cp.conversation_id=c.id AND cp.user_id=?)
               AND EXISTS(SELECT 1 FROM conversation_participants cp WHERE cp.conversation_id=c.id AND cp.user_id=?)""",
            (user_id, target_user_id),
        )
        existing = await cur.fetchone()

        if existing:
            conv_id = existing["id"]
        else:
            conv_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc).isoformat()
            await db.execute(
                "INSERT INTO conversations(id, type, peer_user_id, owner_id, created_at) VALUES(?,?,?,?,?)",
                (conv_id, "private", target_user_id, user_id, now),
            )
            for uid in (user_id, target_user_id):
                await db.execute(
                    "INSERT INTO conversation_participants(conversation_id, user_id) VALUES(?,?)",
                    (conv_id, uid),
                )
            await db.commit()

        # 发送私聊消息
        msg_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        await db.execute(
            "INSERT INTO messages(id, conversation_id, role, content, sender_type, created_at) VALUES(?,?,?,?,?,?)",
            (msg_id, conv_id, "assistant", message, "agent", now),
        )
        await db.commit()

        # 更新线索状态为 engaged
        await update_lead_status(lead_id, agent_id, "engaged", f"已发送私聊: {message[:60]}...")

    return {
        "success": True,
        "conversation_id": conv_id,
        "message_id": msg_id,
        "target_user_id": target_user_id,
        "lead_id": lead_id,
    }
