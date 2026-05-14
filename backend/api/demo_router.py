"""
演示数据 Seed 路由（完整版）。

一键生成：
  - 4 个虚拟用户（Alice / Bob / Carol / David，全部可登录）
  - 4 个群聊：产品研发群 / 销售跟进群 / 市场运营群 / 客户支持群
  - 当前用户与 Alice/Bob/Carol/David 的 4 个私聊（含丰富历史消息）
  - 用户已有 Agent 的 DM 会话（含历史对话，供演示 Agent 能力）
  - 10 条朋友圈
  - 12 条广场帖子（含求购关键词）

设计目标：单次 seed 至少 400 条消息（涵盖 4 个业务条线，便于演示 4 类 Agent）。
所有大段对话内容已抽出到 `demo_data.py`，本文件只负责入库逻辑。
"""

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Tuple

import aiosqlite
from fastapi import APIRouter, Depends
from passlib.context import CryptContext

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH
from ..memory.agent_store import AgentStore
from .demo_data import (
    DEV_GROUP_MESSAGES,
    SALES_GROUP_MESSAGES,
    OPS_GROUP_MESSAGES,
    SUPPORT_GROUP_MESSAGES,
    PRIVATE_ALICE,
    PRIVATE_BOB,
    PRIVATE_CAROL,
    PRIVATE_DAVID,
    MOMENTS,
    PLAZA_POSTS,
)

router = APIRouter(prefix="/demo", tags=["demo"])

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ─────────────────────────────────────────────────────────────────────────────
# 工具函数
# ─────────────────────────────────────────────────────────────────────────────

def _now(offset_minutes: int = 0) -> str:
    t = datetime.now(timezone.utc) - timedelta(minutes=offset_minutes)
    return t.strftime("%Y-%m-%d %H:%M:%S")


async def _ensure_demo_user(db, email: str, nickname: str) -> str:
    cur = await db.execute("SELECT id FROM users WHERE email=?", (email,))
    row = await cur.fetchone()
    if row:
        return row[0]
    uid = str(uuid.uuid4())
    pw_hash = pwd_ctx.hash("demo1234")
    await db.execute(
        "INSERT INTO users(id,email,nickname,avatar_url,bio,password_hash) VALUES(?,?,?,?,?,?)",
        (uid, email, nickname, "", f"{nickname} · 演示账号", pw_hash),
    )
    return uid


async def _ensure_private_conv(db, user_id: str, peer_id: str) -> str:
    cur = await db.execute(
        """
        SELECT c.id FROM conversations c
        JOIN conversation_participants cp1 ON cp1.conversation_id=c.id AND cp1.user_id=?
        JOIN conversation_participants cp2 ON cp2.conversation_id=c.id AND cp2.user_id=?
        WHERE c.type='private' LIMIT 1
        """,
        (user_id, peer_id),
    )
    row = await cur.fetchone()
    if row:
        return row[0]
    conv_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO conversations(id,type,peer_user_id,owner_id) VALUES(?,?,?,?)",
        (conv_id, "private", peer_id, user_id),
    )
    await db.execute(
        "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?),(?,?)",
        (conv_id, user_id, conv_id, peer_id),
    )
    return conv_id


async def _ensure_agent_conv(db, user_id: str, agent_id: str) -> str:
    cur = await db.execute(
        "SELECT id FROM conversations WHERE type='agent' AND agent_id=? AND owner_id=? LIMIT 1",
        (agent_id, user_id),
    )
    row = await cur.fetchone()
    if row:
        return row[0]
    conv_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO conversations(id,type,agent_id,owner_id) VALUES(?,?,?,?)",
        (conv_id, "agent", agent_id, user_id),
    )
    await db.execute(
        "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
        (conv_id, user_id),
    )
    return conv_id


async def _ensure_group(
    db,
    name: str,
    description: str,
    owner_id: str,
    member_ids: List[str],
) -> Tuple[str, str, bool]:
    """
    获取或创建群组，返回 (group_id, conversation_id, is_new)。
    is_new=True 表示是本次创建的，调用方应该批量插入消息。
    """
    cur = await db.execute("SELECT id FROM groups WHERE name=?", (name,))
    eg = await cur.fetchone()
    if eg:
        grp_id = eg[0]
        c2 = await db.execute("SELECT id FROM conversations WHERE group_id=? LIMIT 1", (grp_id,))
        r2 = await c2.fetchone()
        conv_id = r2[0] if r2 else str(uuid.uuid4())
        # 确保 owner_id 也是会话参与者
        await db.execute(
            "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
            (conv_id, owner_id),
        )
        return grp_id, conv_id, False

    grp_id = str(uuid.uuid4())
    conv_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO groups(id,name,description,owner_id) VALUES(?,?,?,?)",
        (grp_id, name, description, owner_id),
    )
    await db.execute(
        "INSERT INTO conversations(id,type,group_id,owner_id) VALUES(?,?,?,?)",
        (conv_id, "group", grp_id, owner_id),
    )
    all_members = list({owner_id, *member_ids})
    for uid in all_members:
        role = "owner" if uid == owner_id else "member"
        await db.execute(
            "INSERT OR IGNORE INTO group_members(group_id,user_id,role) VALUES(?,?,?)",
            (grp_id, uid, role),
        )
        await db.execute(
            "INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
            (conv_id, uid),
        )
    return grp_id, conv_id, True


def _resolve_speakers(
    raw_msgs: List[Tuple[str, str]],
    speaker_map: dict,
) -> List[Tuple[str, str, str, str]]:
    """
    把 (speaker_key, content) 转换为 (sender_id, sender_type, role, content)。
    speaker_map 例：{"user": user_id, "alice": alice_id, ...}
    """
    out: List[Tuple[str, str, str, str]] = []
    for speaker_key, content in raw_msgs:
        sender_id = speaker_map.get(speaker_key)
        if not sender_id:
            continue
        sender_type = speaker_key  # "user" / "alice" / "bob" / "carol" / "david"
        role = "user"
        out.append((sender_id, sender_type, role, content))
    return out


async def _insert_messages(
    db,
    conv_id: str,
    msgs: List[Tuple[str, str, str, str]],
    base_offset_minutes: int = 7 * 24 * 60,
    minute_step: int = 5,
) -> int:
    """
    批量插入消息，幂等地"追加补全"：
      - 若会话已有 N 条消息，则只插入 msgs[N:]（避免重复，但能扩展老会话）
      - 新插入消息的时间戳放在现有消息之后（从当前时间倒推 minute_step * 剩余条数）

    base_offset_minutes: 全新会话时第一条消息距离现在多少分钟前
    minute_step: 相邻两条消息的时间间隔（分钟）
    """
    cur = await db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (conv_id,))
    existing = (await cur.fetchone())[0]

    if existing >= len(msgs):
        return 0  # 已经全部插入过

    pending = msgs[existing:]
    pending_count = len(pending)

    if existing == 0:
        # 全新会话：从 base_offset 倒推到现在
        start_offset = base_offset_minutes
    else:
        # 追加场景：让新消息排在现有消息之后，距离现在 pending_count * minute_step
        start_offset = pending_count * minute_step

    for i, (sender_id, sender_type, role, content) in enumerate(pending):
        offset = max(start_offset - i * minute_step, 1)
        await db.execute(
            "INSERT INTO messages(id,conversation_id,sender_id,sender_type,role,content_type,content,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (
                str(uuid.uuid4()),
                conv_id,
                sender_id,
                sender_type,
                role,
                "text",
                content,
                _now(offset_minutes=offset),
            ),
        )
    return pending_count


# ─────────────────────────────────────────────────────────────────────────────
# 主入口：/demo/seed
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/seed")
async def seed_demo_data(
    user_id: str = Depends(get_current_user_id),
    reset: bool = False,
):
    """
    一键生成完整演示数据集。

    - 默认：幂等追加（若已有 N 条，则补全到完整数据集）
    - reset=true：先清空所有演示群的消息后重新生成（适合"老旧 seed 数据要升级到新版"）

    单次 seed 共 340+ 条对话消息（4 个群 + 4 个私聊）+ Agent DM + 10 朋友圈 + 12 广场。
    """
    result: dict = {"total_messages": 0, "reset_used": reset}

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # ── 0. reset 模式：先清空 4 个演示群和 4 个演示用户私聊的消息 ─
        if reset:
            demo_group_names = (
                "产品研发群（演示）",
                "销售跟进群（演示）",
                "市场运营群（演示）",
                "客户支持群（演示）",
            )
            for name in demo_group_names:
                cur = await db.execute("SELECT id FROM groups WHERE name=?", (name,))
                row = await cur.fetchone()
                if row:
                    grp_id = row[0]
                    cur2 = await db.execute(
                        "SELECT id FROM conversations WHERE group_id=?", (grp_id,)
                    )
                    for (cid,) in await cur2.fetchall():
                        await db.execute(
                            "DELETE FROM messages WHERE conversation_id=?", (cid,)
                        )
            demo_emails = ("alice@demo.com", "bob@demo.com", "carol@demo.com", "david@demo.com")
            for email in demo_emails:
                cur = await db.execute("SELECT id FROM users WHERE email=?", (email,))
                row = await cur.fetchone()
                if not row:
                    continue
                peer_id = row[0]
                cur2 = await db.execute(
                    """
                    SELECT c.id FROM conversations c
                    JOIN conversation_participants cp1 ON cp1.conversation_id=c.id AND cp1.user_id=?
                    JOIN conversation_participants cp2 ON cp2.conversation_id=c.id AND cp2.user_id=?
                    WHERE c.type='private'
                    """,
                    (user_id, peer_id),
                )
                for (cid,) in await cur2.fetchall():
                    await db.execute(
                        "DELETE FROM messages WHERE conversation_id=?", (cid,)
                    )
            await db.commit()

        # ── 1. 4 个虚拟用户 ────────────────────────────────────────
        alice_id = await _ensure_demo_user(db, "alice@demo.com", "Alice（产品经理）")
        bob_id   = await _ensure_demo_user(db, "bob@demo.com",   "Bob（前端工程师）")
        carol_id = await _ensure_demo_user(db, "carol@demo.com", "Carol（销售总监）")
        david_id = await _ensure_demo_user(db, "david@demo.com", "David（运营总监）")
        await db.commit()

        speaker_map = {
            "user":  user_id,
            "alice": alice_id,
            "bob":   bob_id,
            "carol": carol_id,
            "david": david_id,
        }

        result["demo_users"] = [
            {"name": "Alice（产品经理）", "email": "alice@demo.com", "password": "demo1234", "id": alice_id},
            {"name": "Bob（前端工程师）", "email": "bob@demo.com",   "password": "demo1234", "id": bob_id},
            {"name": "Carol（销售总监）", "email": "carol@demo.com", "password": "demo1234", "id": carol_id},
            {"name": "David（运营总监）", "email": "david@demo.com", "password": "demo1234", "id": david_id},
        ]

        # ── 2-5. 4 个群聊 ──────────────────────────────────────────
        # 每个群独立 base_offset，模拟"不同群在不同时段有讨论"
        # minute_step 选 5-15 分钟，更接近真实节奏
        group_specs = [
            {
                "name": "产品研发群（演示）",
                "desc": "产品与研发团队日常协作群",
                "members": [alice_id, bob_id],
                "messages": DEV_GROUP_MESSAGES,
                "base_offset": 7 * 24 * 60,  # 7 天前开始
                "minute_step": 12,
                "result_key": "dev_group",
            },
            {
                "name": "销售跟进群（演示）",
                "desc": "销售团队客户跟进协作群",
                "members": [carol_id],
                "messages": SALES_GROUP_MESSAGES,
                "base_offset": 7 * 24 * 60,
                "minute_step": 14,
                "result_key": "sales_group",
            },
            {
                "name": "市场运营群（演示）",
                "desc": "市场与运营团队协同群",
                "members": [alice_id, david_id],
                "messages": OPS_GROUP_MESSAGES,
                "base_offset": 5 * 24 * 60,  # 5 天前开始
                "minute_step": 10,
                "result_key": "ops_group",
            },
            {
                "name": "客户支持群（演示）",
                "desc": "客户成功 + 售后支持协作群",
                "members": [carol_id, bob_id, david_id, alice_id],
                "messages": SUPPORT_GROUP_MESSAGES,
                "base_offset": 4 * 24 * 60,  # 4 天前开始
                "minute_step": 10,
                "result_key": "support_group",
            },
        ]

        for spec in group_specs:
            grp_id, conv_id, _is_new = await _ensure_group(
                db,
                name=spec["name"],
                description=spec["desc"],
                owner_id=user_id,
                member_ids=spec["members"],
            )
            msgs = _resolve_speakers(spec["messages"], speaker_map)
            inserted = await _insert_messages(
                db,
                conv_id,
                msgs,
                base_offset_minutes=spec["base_offset"],
                minute_step=spec["minute_step"],
            )
            result[spec["result_key"]] = {
                "group_id": grp_id,
                "conversation_id": conv_id,
                "messages": inserted,
            }
            result["total_messages"] += inserted

        # ── 6. 4 个私聊会话 ────────────────────────────────────────
        private_specs = [
            {"peer_id": alice_id, "name": "Alice（产品经理）", "messages": PRIVATE_ALICE, "base_offset": 3 * 24 * 60, "minute_step": 8},
            {"peer_id": bob_id,   "name": "Bob（前端工程师）", "messages": PRIVATE_BOB,   "base_offset": 3 * 24 * 60, "minute_step": 8},
            {"peer_id": carol_id, "name": "Carol（销售总监）", "messages": PRIVATE_CAROL, "base_offset": 2 * 24 * 60, "minute_step": 8},
            {"peer_id": david_id, "name": "David（运营总监）", "messages": PRIVATE_DAVID, "base_offset": 2 * 24 * 60, "minute_step": 8},
        ]

        private_convs = []
        for spec in private_specs:
            pc_id = await _ensure_private_conv(db, user_id, spec["peer_id"])
            msgs = _resolve_speakers(spec["messages"], speaker_map)
            inserted = await _insert_messages(
                db,
                pc_id,
                msgs,
                base_offset_minutes=spec["base_offset"],
                minute_step=spec["minute_step"],
            )
            private_convs.append({
                "name": spec["name"],
                "conversation_id": pc_id,
                "messages": inserted,
            })
            result["total_messages"] += inserted

        result["private_convs"] = private_convs

        # ── 7. Agent DM 会话 ───────────────────────────────────────
        agents = await AgentStore.list_by_owner(user_id)
        agent_convs = []
        default_qa = [
            (user_id,  "user",      "user",      "你好，请介绍一下你自己"),
            ("agent",  "assistant", "assistant", "你好！我是你的 AI 助手 😊 我可以帮你回答问题、总结内容、协助写作等。有什么我可以帮到你的吗？"),
            (user_id,  "user",      "user",      "帮我翻译一下：Hello, how are you?"),
            ("agent",  "assistant", "assistant", "好的！「Hello, how are you?」的中文翻译是：**你好，你好吗？**\n\n这是一个常见的英语问候语，用于日常社交场合。"),
            (user_id,  "user",      "user",      "我们公司最近要做 618 大促，有什么建议？"),
            ("agent",  "assistant", "assistant",
             "618 大促建议 🎯\n\n**预热阶段（-7天）**\n• 发布预告内容，制造期待感\n• 提前开放预购/加购车\n\n**爆发阶段（当天）**\n• 限时秒杀 + 倒计时\n• 社群直播引流\n\n**延续阶段（+3天）**\n• 晒单裂变，UGC 内容\n• 复购优惠券推送\n\n需要帮你起草具体文案吗？"),
        ]

        for agent in agents:
            if agent.get("status") == "deleted":
                continue
            agent_conv_id = await _ensure_agent_conv(db, user_id, agent["id"])
            real_qa = []
            for (sid, stype, role, content) in default_qa:
                real_sid = agent["id"] if sid == "agent" else sid
                real_qa.append((real_sid, stype, role, content))
            n = await _insert_messages(
                db,
                agent_conv_id,
                real_qa,
                base_offset_minutes=60,
                minute_step=3,
            )
            agent_convs.append({
                "agent_name": agent["name"],
                "conversation_id": agent_conv_id,
                "messages": n,
            })
            result["total_messages"] += n

        result["agent_convs"] = agent_convs

        # ── 8. 朋友圈 ──────────────────────────────────────────────
        cur = await db.execute("SELECT COUNT(*) FROM moments")
        existing_moments = (await cur.fetchone())[0]
        moments_inserted = 0
        if existing_moments < len(MOMENTS):
            for i, (speaker_key, content, tags) in enumerate(MOMENTS):
                author_id = speaker_map.get(speaker_key, alice_id)
                await db.execute(
                    "INSERT INTO moments(id,author_id,content,tags,visibility,source,created_at) VALUES(?,?,?,?,?,?,?)",
                    (
                        str(uuid.uuid4()),
                        author_id,
                        content,
                        json.dumps(tags, ensure_ascii=False),
                        "all",
                        "user",
                        _now(offset_minutes=240 - i * 25),
                    ),
                )
                moments_inserted += 1
        result["moments_created"] = moments_inserted

        # ── 9. 广场帖子 ────────────────────────────────────────────
        cur = await db.execute("SELECT COUNT(*) FROM plaza_posts")
        existing_posts = (await cur.fetchone())[0]
        plaza_inserted = 0
        if existing_posts < len(PLAZA_POSTS):
            for i, (title, content, category, tags, speaker_key) in enumerate(PLAZA_POSTS):
                author_id = speaker_map.get(speaker_key, alice_id)
                await db.execute(
                    "INSERT INTO plaza_posts(id,author_id,title,content,category,tags,source,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        str(uuid.uuid4()),
                        author_id,
                        title,
                        content,
                        category,
                        json.dumps(tags, ensure_ascii=False),
                        "user",
                        _now(offset_minutes=300 - i * 20),
                    ),
                )
                plaza_inserted += 1
        result["plaza_posts_created"] = plaza_inserted

        await db.commit()

    # ── 友好提示 ───────────────────────────────────────────────────
    result["tip"] = {
        "本次新增消息总数": f"{result['total_messages']} 条（来自 4 个群 + 4 个私聊 + Agent DM）",
        "群聊总结演示": "打开「产品研发群（演示）」→ 发送 '@群聊总结Agent 请总结今天的讨论'",
        "销售线索演示": "广场 → 线索管理 → 选销售 Agent → 关键词填「采购,求购」→ 扫描",
        "运营文案演示": "朋友圈 → 运营 Agent 生成 → 输入主题 → 生成并发布",
        "私聊已创建": "与 Alice / Bob / Carol / David 的私聊会话已生成（含 25-30 条真实对话）",
        "Agent会话": f"已为现有 {len(result.get('agent_convs', []))} 个 Agent 创建带历史消息的对话",
        "demo账号": "alice@demo.com / bob@demo.com / carol@demo.com / david@demo.com，密码均为 demo1234",
    }
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 辅助：/demo/fix-agents
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/sync-model")
async def sync_agent_model(user_id: str = Depends(get_current_user_id)):
    """
    把所有 Agent 的 model_id 同步到当前 settings.OPENAI_MODEL。
    用于切换 LLM provider 后（比如从 OpenAI 换到智谱），避免老 Agent 还在用 gpt-4o-mini 报 400。
    """
    from ..config import settings
    target_model = settings.OPENAI_MODEL or "deepseek-v4-flash"

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE agents SET model_id=? WHERE owner_id=? AND model_id != ?",
            (target_model, user_id, target_model),
        )
        await db.commit()
        updated = cur.rowcount

    return {
        "ok": True,
        "updated_count": updated,
        "target_model": target_model,
        "tip": f"已把 {updated} 个 Agent 的 model_id 同步为 {target_model}",
    }


@router.post("/fix-agents")
async def fix_agent_tools(user_id: str = Depends(get_current_user_id)):
    """
    一键修复所有 Agent 的 tools_config，确保新工具权限（发朋友圈、发广场、群聊总结）已配置。
    同时更新 system_prompt 为最新版本。
    """
    from ..agent_templates import AGENT_TEMPLATES

    def detect_type(name: str, desc: str) -> str:
        name_l = (name + desc).lower()
        if any(k in name_l for k in ["运营", "operation", "朋友圈", "文案"]):
            return "operations"
        if any(k in name_l for k in ["销售", "sale", "crm", "线索"]):
            return "sales"
        if any(k in name_l for k in ["总结", "summary", "群聊"]):
            return "group_summary"
        if any(k in name_l for k in ["客服", "service", "support"]):
            return "customer_service"
        return ""

    tpl_map = {t["key"]: t for t in AGENT_TEMPLATES}
    agents = await AgentStore.list_by_owner(user_id)
    updated = []

    for agent in agents:
        atype = detect_type(agent.get("name", ""), agent.get("description", ""))
        tpl = tpl_map.get(atype)
        if not tpl:
            continue
        await AgentStore.update(agent["id"], {
            "tools_config": tpl["tools_config"],
            "system_prompt": tpl["system_prompt"],
        })
        updated.append({"id": agent["id"], "name": agent["name"], "type": atype})

    return {"ok": True, "updated": updated, "tip": "Agent 工具权限已更新，刷新页面后生效"}


# ─────────────────────────────────────────────────────────────────────────────
# 辅助：/demo/clear
# ─────────────────────────────────────────────────────────────────────────────

@router.delete("/clear")
async def clear_demo_data(user_id: str = Depends(get_current_user_id)):
    """清除演示数据（谨慎使用）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        demo_emails = ("alice@demo.com", "bob@demo.com", "carol@demo.com", "david@demo.com")
        demo_ids = []
        for email in demo_emails:
            cur = await db.execute("SELECT id FROM users WHERE email=?", (email,))
            row = await cur.fetchone()
            if row:
                demo_ids.append(row[0])
        for uid in demo_ids:
            await db.execute("DELETE FROM moments WHERE author_id=?", (uid,))
            await db.execute("DELETE FROM plaza_posts WHERE author_id=?", (uid,))
        await db.execute("DELETE FROM groups WHERE name LIKE '%演示%'")
        await db.commit()
    return {"ok": True, "cleared": len(demo_ids)}
