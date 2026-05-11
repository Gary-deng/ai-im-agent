"""广场路由：帖子信息流 + 销售 Agent 线索扫描。"""

import json
import uuid
from typing import List, Optional

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH

router = APIRouter(prefix="/plaza", tags=["plaza"])


class PostCreateRequest(BaseModel):
    title: str
    content: str
    category: str = "general"
    tags: List[str] = []
    media_urls: List[str] = []


@router.post("/posts", status_code=status.HTTP_201_CREATED)
async def create_post(body: PostCreateRequest, user_id: str = Depends(get_current_user_id)):
    pid = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO plaza_posts(id,author_id,title,content,category,tags,media_urls,source) VALUES(?,?,?,?,?,?,?,?)",
            (pid, user_id, body.title, body.content, body.category,
             json.dumps(body.tags), json.dumps(body.media_urls), "user"),
        )
        await db.commit()
    return {"id": pid, "title": body.title, "author_id": user_id}


@router.get("/posts")
async def list_posts(
    category: Optional[str] = Query(None),
    limit: int = Query(30, le=100),
    user_id: str = Depends(get_current_user_id),
):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if category:
            cur = await db.execute(
                """
                SELECT p.*, u.nickname as author_name, u.avatar_url as author_avatar
                FROM plaza_posts p JOIN users u ON u.id=p.author_id
                WHERE p.category=? ORDER BY p.created_at DESC LIMIT ?
                """,
                (category, limit),
            )
        else:
            cur = await db.execute(
                """
                SELECT p.*, u.nickname as author_name, u.avatar_url as author_avatar
                FROM plaza_posts p JOIN users u ON u.id=p.author_id
                ORDER BY p.created_at DESC LIMIT ?
                """,
                (limit,),
            )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


@router.get("/posts/{post_id}")
async def get_post(post_id: str, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT p.*, u.nickname as author_name, u.avatar_url as author_avatar
            FROM plaza_posts p JOIN users u ON u.id=p.author_id WHERE p.id=?
            """,
            (post_id,),
        )
        row = await cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="帖子不存在")
        await db.execute("UPDATE plaza_posts SET view_count=view_count+1 WHERE id=?", (post_id,))
        await db.commit()
    return dict(row)


# ── 销售 Agent 线索扫描 ──────────────────────────────────────────────────────
class LeadScanRequest(BaseModel):
    agent_id: str
    keywords: List[str] = []
    max_posts: int = 10


@router.post("/leads/scan")
async def scan_leads(body: LeadScanRequest, user_id: str = Depends(get_current_user_id)):
    """销售 Agent 扫描广场帖子，识别潜在线索，写入 plaza_leads 表。"""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        # 关键词过滤帖子
        if body.keywords:
            like_clauses = " OR ".join(["content LIKE ?" for _ in body.keywords])
            params = [f"%{kw}%" for kw in body.keywords] + [body.max_posts]
            cur = await db.execute(
                f"SELECT id,author_id,title,content,tags FROM plaza_posts WHERE {like_clauses} ORDER BY created_at DESC LIMIT ?",
                params,
            )
        else:
            cur = await db.execute(
                "SELECT id,author_id,title,content,tags FROM plaza_posts ORDER BY created_at DESC LIMIT ?",
                (body.max_posts,),
            )
        posts = await cur.fetchall()

    leads_created = []
    for post in posts:
        # 打分（mock：根据关键词匹配数量）
        post_dict = dict(post)
        score = sum(
            1 for kw in body.keywords
            if kw.lower() in (post_dict["content"] or "").lower()
        ) * 20
        # 避免重复线索
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT id FROM plaza_leads WHERE post_id=? AND agent_id=?",
                (post_dict["id"], body.agent_id),
            )
            if await cur.fetchone():
                continue
            lead_id = str(uuid.uuid4())
            await db.execute(
                "INSERT INTO plaza_leads(id,post_id,agent_id,user_id,lead_score,tags) VALUES(?,?,?,?,?,?)",
                (lead_id, post_dict["id"], body.agent_id, post_dict["author_id"],
                 min(score, 100), post_dict["tags"] or "[]"),
            )
            await db.commit()
        leads_created.append({
            "lead_id": lead_id,
            "post_id": post_dict["id"],
            "title": post_dict["title"],
            "lead_score": min(score, 100),
            "user_id": post_dict["author_id"],
        })

    return {"leads_created": len(leads_created), "leads": leads_created}


@router.get("/leads")
async def list_leads(
    agent_id: str = Query(...),
    status: Optional[str] = Query(None),
    user_id: str = Depends(get_current_user_id),
):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if status:
            cur = await db.execute(
                """
                SELECT l.*, p.title as post_title, u.nickname as user_name, u.avatar_url as user_avatar
                FROM plaza_leads l
                JOIN plaza_posts p ON p.id=l.post_id
                JOIN users u ON u.id=l.user_id
                WHERE l.agent_id=? AND l.status=?
                ORDER BY l.lead_score DESC, l.created_at DESC
                """,
                (agent_id, status),
            )
        else:
            cur = await db.execute(
                """
                SELECT l.*, p.title as post_title, u.nickname as user_name, u.avatar_url as user_avatar
                FROM plaza_leads l
                JOIN plaza_posts p ON p.id=l.post_id
                JOIN users u ON u.id=l.user_id
                WHERE l.agent_id=?
                ORDER BY l.lead_score DESC, l.created_at DESC
                """,
                (agent_id,),
            )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


class LeadUpdateRequest(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None


@router.patch("/leads/{lead_id}")
async def update_lead(lead_id: str, body: LeadUpdateRequest, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        if body.status:
            await db.execute("UPDATE plaza_leads SET status=? WHERE id=?", (body.status, lead_id))
        if body.notes is not None:
            await db.execute("UPDATE plaza_leads SET notes=? WHERE id=?", (body.notes, lead_id))
        await db.commit()
    return {"ok": True}
