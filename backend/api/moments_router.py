"""朋友圈路由：发帖、点赞、评论 + 运营 Agent 集成。"""

import json
import uuid

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH

router = APIRouter(prefix="/moments", tags=["moments"])


class MomentCreateRequest(BaseModel):
    content: str
    media_urls: List[str] = []
    tags: List[str] = []
    visibility: str = "all"


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_moment(body: MomentCreateRequest, user_id: str = Depends(get_current_user_id)):
    mid = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO moments(id,author_id,content,media_urls,tags,visibility,source) VALUES(?,?,?,?,?,?,?)",
            (mid, user_id, body.content, json.dumps(body.media_urls),
             json.dumps(body.tags), body.visibility, "user"),
        )
        await db.commit()
    return {"id": mid, "author_id": user_id, "content": body.content}


@router.get("")
async def list_moments(limit: int = 30, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT m.id, m.author_id, m.content, m.media_urls, m.tags,
                   m.visibility, m.like_count, m.comment_count, m.source, m.created_at,
                   u.nickname as author_name, u.avatar_url as author_avatar,
                   EXISTS(SELECT 1 FROM moment_likes WHERE moment_id=m.id AND user_id=?) as is_liked
            FROM moments m
            JOIN users u ON u.id=m.author_id
            WHERE m.visibility='all'
            ORDER BY m.created_at DESC LIMIT ?
            """,
            (user_id, limit),
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


@router.post("/{moment_id}/like")
async def toggle_like(moment_id: str, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT 1 FROM moment_likes WHERE moment_id=? AND user_id=?",
            (moment_id, user_id),
        )
        existing = await cur.fetchone()
        if existing:
            await db.execute("DELETE FROM moment_likes WHERE moment_id=? AND user_id=?", (moment_id, user_id))
            await db.execute("UPDATE moments SET like_count=MAX(0,like_count-1) WHERE id=?", (moment_id,))
            liked = False
        else:
            await db.execute("INSERT INTO moment_likes(moment_id,user_id) VALUES(?,?)", (moment_id, user_id))
            await db.execute("UPDATE moments SET like_count=like_count+1 WHERE id=?", (moment_id,))
            liked = True
        await db.commit()
    return {"liked": liked}


class CommentRequest(BaseModel):
    content: str


@router.post("/{moment_id}/comments", status_code=status.HTTP_201_CREATED)
async def add_comment(moment_id: str, body: CommentRequest, user_id: str = Depends(get_current_user_id)):
    cid = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO moment_comments(id,moment_id,author_id,content) VALUES(?,?,?,?)",
            (cid, moment_id, user_id, body.content),
        )
        await db.execute("UPDATE moments SET comment_count=comment_count+1 WHERE id=?", (moment_id,))
        await db.commit()
    return {"id": cid, "moment_id": moment_id, "content": body.content, "author_id": user_id}


@router.get("/{moment_id}/comments")
async def list_comments(moment_id: str, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT mc.id, mc.moment_id, mc.author_id, mc.content, mc.created_at,
                   u.nickname as author_name, u.avatar_url as author_avatar
            FROM moment_comments mc JOIN users u ON u.id=mc.author_id
            WHERE mc.moment_id=? ORDER BY mc.created_at ASC
            """,
            (moment_id,),
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


# ── 运营 Agent 内容生成 ──────────────────────────────────────────────────────
class AgentPostRequest(BaseModel):
    agent_id: str
    prompt: str
    tags: List[str] = []


@router.post("/agent-draft", status_code=status.HTTP_201_CREATED)
async def agent_draft_moment(body: AgentPostRequest, user_id: str = Depends(get_current_user_id)):
    """
    调用运营 Agent 生成朋友圈草稿（写入 pending_actions，等待人工审核后发布）。
    """
    from ..memory.pending_store import PendingStore
    action_id = await PendingStore.enqueue(
        agent_id=body.agent_id,
        action_type="publish_moment",
        payload={"prompt": body.prompt, "tags": body.tags, "author_id": user_id},
        invocation_id=None,
        expires_in_seconds=86400,
    )
    return {"action_id": action_id, "status": "pending", "message": "草稿已进入审批队列"}


@router.post("/agent-publish/{action_id}")
async def publish_agent_moment(action_id: str, user_id: str = Depends(get_current_user_id)):
    """
    直接发布 Agent 生成的朋友圈（跳过审批，快速演示用）。
    在真实 HR 流程中应通过 /agents/{id}/pending-actions/{action_id}/review 审批。
    """
    from ..memory.pending_store import PendingStore
    action = await PendingStore.get(action_id)
    if not action:
        raise HTTPException(status_code=404, detail="行动记录不存在")
    payload = action.get("payload", {})

    # 调用 LLM 生成内容（mock 或真实）
    from ..llm_client import get_client, has_real_llm
    from ..config import settings
    content = payload.get("prompt", "（Agent 生成内容）")
    if has_real_llm():
        try:
            client = get_client()
            resp = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "你是运营助手，擅长撰写朋友圈营销文案，语言活泼，带 emoji，不超过150字。"},
                    {"role": "user", "content": f"请生成一条朋友圈文案，主题：{content}"},
                ],
                max_tokens=200,
            )
            content = resp.choices[0].message.content or content
        except Exception:
            pass

    mid = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO moments(id,author_id,content,tags,source) VALUES(?,?,?,?,?)",
            (mid, payload.get("author_id", user_id), content,
             json.dumps(payload.get("tags", [])), "agent"),
        )
        await db.commit()
    await PendingStore.review(action_id, "approved", user_id, "已发布")
    return {"id": mid, "content": content, "source": "agent"}
