"""群聊路由：群组 CRUD + 群成员管理 + 群聊会话创建。"""

import json
import uuid

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH

router = APIRouter(prefix="/groups", tags=["groups"])


class GroupCreateRequest(BaseModel):
    name: str
    description: str = ""
    avatar_url: str = ""
    bound_agent_id: Optional[str] = None
    member_ids: List[str] = []


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_group(body: GroupCreateRequest, user_id: str = Depends(get_current_user_id)):
    group_id = str(uuid.uuid4())
    conv_id = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO groups(id,name,avatar_url,description,owner_id,bound_agent_id) VALUES(?,?,?,?,?,?)",
            (group_id, body.name, body.avatar_url, body.description, user_id, body.bound_agent_id),
        )
        # 群主入群
        all_members = list({user_id} | set(body.member_ids))
        for mid in all_members:
            role = "owner" if mid == user_id else "member"
            await db.execute(
                "INSERT OR IGNORE INTO group_members(group_id,user_id,role) VALUES(?,?,?)",
                (group_id, mid, role),
            )
        # 创建对应会话
        await db.execute(
            "INSERT INTO conversations(id,type,group_id,owner_id) VALUES(?,?,?,?)",
            (conv_id, "group", group_id, user_id),
        )
        for mid in all_members:
            await db.execute(
                "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                (conv_id, mid),
            )
        await db.commit()
    return {"id": group_id, "name": body.name, "conversation_id": conv_id, "owner_id": user_id}


@router.get("")
async def list_my_groups(user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT g.id, g.name, g.avatar_url, g.description, g.owner_id, g.bound_agent_id, g.created_at,
                   (SELECT id FROM conversations WHERE group_id=g.id LIMIT 1) as conversation_id,
                   (SELECT COUNT(*) FROM group_members WHERE group_id=g.id) as member_count
            FROM groups g
            JOIN group_members gm ON gm.group_id=g.id AND gm.user_id=?
            ORDER BY g.created_at DESC
            """,
            (user_id,),
        )
        rows = await cur.fetchall()
    return [dict(r) for r in rows]


@router.get("/{group_id}")
async def get_group(group_id: str, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM groups WHERE id=?", (group_id,))
        grp = await cur.fetchone()
        if not grp:
            raise HTTPException(status_code=404, detail="群组不存在")
        cur = await db.execute(
            """
            SELECT gm.user_id, gm.role, gm.joined_at, u.nickname, u.avatar_url
            FROM group_members gm JOIN users u ON u.id=gm.user_id
            WHERE gm.group_id=?
            """,
            (group_id,),
        )
        members = await cur.fetchall()
    return {**dict(grp), "members": [dict(m) for m in members]}


class AddMemberRequest(BaseModel):
    user_ids: List[str]


@router.post("/{group_id}/members", status_code=status.HTTP_201_CREATED)
async def add_members(group_id: str, body: AddMemberRequest, user_id: str = Depends(get_current_user_id)):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM conversations WHERE group_id=? LIMIT 1", (group_id,))
        conv = await cur.fetchone()
        conv_id = conv["id"] if conv else None
        for uid in body.user_ids:
            await db.execute(
                "INSERT OR IGNORE INTO group_members(group_id,user_id,role) VALUES(?,?,'member')",
                (group_id, uid),
            )
            if conv_id:
                await db.execute(
                    "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                    (conv_id, uid),
                )
        await db.commit()
    return {"ok": True}


class BindAgentRequest(BaseModel):
    agent_id: Optional[str] = None


@router.put("/{group_id}/bind-agent")
async def bind_agent(group_id: str, body: BindAgentRequest, user_id: str = Depends(get_current_user_id)):
    """将 Agent 绑定到群聊（触发 @Agent 自动响应）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE groups SET bound_agent_id=? WHERE id=? AND owner_id=?",
            (body.agent_id, group_id, user_id),
        )
        await db.commit()
    return {"ok": True, "bound_agent_id": body.agent_id}


@router.post("/{group_id}/summarize")
async def summarize_group(
    group_id: str,
    user_id: str = Depends(get_current_user_id),
):
    """一键总结指定群聊，返回结构化摘要（供前端弹窗展示）。"""
    from ..tools.group_tools import summarize_group_chat
    summary = await summarize_group_chat(group_id, limit=60)
    return {"summary": summary, "group_id": group_id}
