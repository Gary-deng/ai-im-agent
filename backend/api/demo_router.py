"""
演示数据 Seed 路由（完整版）。
一键生成：
  - 3 个虚拟用户（可登录）
  - 2 个群聊（含逼真历史消息）
  - 用户与 Alice/Bob/Carol 的私聊会话（含消息）
  - 用户已有 Agent 的 DM 会话（含历史对话，供演示 Agent 能力）
  - 5 条朋友圈
  - 8 条广场帖子（含求购关键词）
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import aiosqlite
from fastapi import APIRouter, Depends
from passlib.context import CryptContext

from ..auth.dependencies import get_current_user_id
from ..memory.db import DB_PATH
from ..memory.agent_store import AgentStore

router = APIRouter(prefix="/demo", tags=["demo"])

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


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
    """获取或创建两个用户之间的私聊会话，返回 conversation_id。"""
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
    """获取或创建用户与 Agent 的 DM 会话。"""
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


async def _insert_messages(db, conv_id: str, msgs: list, base_offset: int = 0):
    """批量插入消息，自动去重（若该会话已有消息则跳过）。"""
    cur = await db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (conv_id,))
    if (await cur.fetchone())[0] > 0:
        return 0
    for i, (sender_id, sender_type, role, content) in enumerate(msgs):
        await db.execute(
            "INSERT INTO messages(id,conversation_id,sender_id,sender_type,role,content_type,content,created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), conv_id, sender_id, sender_type, role, "text", content,
             _now(offset_minutes=base_offset - i * 3)),
        )
    return len(msgs)


@router.post("/seed")
async def seed_demo_data(user_id: str = Depends(get_current_user_id)):
    """
    一键生成完整演示数据集。幂等：重复调用只补充缺失数据。
    """
    result: dict = {}

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # ── 1. 虚拟用户 ───────────────────────────────────────────────────
        alice_id = await _ensure_demo_user(db, "alice@demo.com", "Alice（产品经理）")
        bob_id   = await _ensure_demo_user(db, "bob@demo.com",   "Bob（前端工程师）")
        carol_id = await _ensure_demo_user(db, "carol@demo.com", "Carol（销售总监）")
        await db.commit()

        result["demo_users"] = [
            {"name": "Alice（产品经理）", "email": "alice@demo.com", "password": "demo1234", "id": alice_id},
            {"name": "Bob（前端工程师）", "email": "bob@demo.com",   "password": "demo1234", "id": bob_id},
            {"name": "Carol（销售总监）", "email": "carol@demo.com", "password": "demo1234", "id": carol_id},
        ]

        # ── 2. 产品研发群（20条消息）──────────────────────────────────────
        grp1_id, conv1_id = str(uuid.uuid4()), str(uuid.uuid4())
        cur = await db.execute("SELECT id FROM groups WHERE name='产品研发群（演示）'")
        eg = await cur.fetchone()
        if not eg:
            await db.execute(
                "INSERT INTO groups(id,name,description,owner_id) VALUES(?,?,?,?)",
                (grp1_id, "产品研发群（演示）", "产品与研发团队日常协作群", user_id),
            )
            await db.execute(
                "INSERT INTO conversations(id,type,group_id,owner_id) VALUES(?,?,?,?)",
                (conv1_id, "group", grp1_id, user_id),
            )
            for uid in [user_id, alice_id, bob_id]:
                role = "owner" if uid == user_id else "member"
                await db.execute("INSERT OR IGNORE INTO group_members(group_id,user_id,role) VALUES(?,?,?)",
                                 (grp1_id, uid, role))
                await db.execute("INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                                 (conv1_id, uid))
        else:
            grp1_id = eg[0]
            c2 = await db.execute("SELECT id FROM conversations WHERE group_id=? LIMIT 1", (grp1_id,))
            r2 = await c2.fetchone()
            conv1_id = r2[0] if r2 else conv1_id
            # 确保当前用户也在参与者里
            await db.execute("INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                             (conv1_id, user_id))

        dev_msgs = [
            (alice_id, "alice", "user", "大家好，今天我们来讨论一下下个版本的功能规划 📋"),
            (bob_id,   "bob",   "user", "收到，我这边已经评估了技术可行性，可以分享一下"),
            (alice_id, "alice", "user", "好的，先讲下背景：客户反馈搜索功能响应太慢，平均 3 秒以上"),
            (bob_id,   "bob",   "user", "主要瓶颈在数据库查询，建议加索引 + 引入 Redis 缓存，预计能降到 500ms"),
            (user_id,  "user",  "user", "Redis 这个方案我支持，但是成本呢？需要评估"),
            (alice_id, "alice", "user", "我来算一下，Redis 云版本每月大概 500 元，性价比还可以"),
            (bob_id,   "bob",   "user", "另外我还发现，移动端首屏加载也有问题，需要做懒加载优化"),
            (user_id,  "user",  "user", "这两个问题都很重要，咱们怎么排优先级？"),
            (alice_id, "alice", "user", "搜索问题影响 70% 的用户，建议优先解决。移动端问题排第二"),
            (bob_id,   "bob",   "user", "同意，搜索优化我预计需要 3 天，移动端大概 5 天"),
            (user_id,  "user",  "user", "好，那就这样决定。Bob 先做搜索优化，下周三交付"),
            (alice_id, "alice", "user", "我来写 PRD 文档，今天下班前发给大家"),
            (bob_id,   "bob",   "user", "需要注意一点：加 Redis 需要运维配合，要先申请资源"),
            (user_id,  "user",  "user", "这个我来协调运维，今天就发申请"),
            (alice_id, "alice", "user", "还有一件事，下个月有个 KA 客户要来参观，系统要稳定"),
            (bob_id,   "bob",   "user", "了解，我会做好测试，不会出问题的"),
            (user_id,  "user",  "user", "好，另外 UI 方面有没有要改的？"),
            (alice_id, "alice", "user", "有几个按钮的颜色不统一，我标注在 Figma 里了"),
            (bob_id,   "bob",   "user", "好的，我顺手改了，不用单独排期"),
            (alice_id, "alice", "user", "太好了，那本次会议就到这里，大家加油 💪"),
        ]
        n1 = await _insert_messages(db, conv1_id, dev_msgs, base_offset=60)
        result["dev_group"] = {"group_id": grp1_id, "conversation_id": conv1_id, "messages": n1}

        # ── 3. 销售跟进群（15条消息）──────────────────────────────────────
        grp2_id, conv2_id = str(uuid.uuid4()), str(uuid.uuid4())
        cur = await db.execute("SELECT id FROM groups WHERE name='销售跟进群（演示）'")
        eg2 = await cur.fetchone()
        if not eg2:
            await db.execute(
                "INSERT INTO groups(id,name,description,owner_id) VALUES(?,?,?,?)",
                (grp2_id, "销售跟进群（演示）", "销售团队客户跟进协作群", user_id),
            )
            await db.execute(
                "INSERT INTO conversations(id,type,group_id,owner_id) VALUES(?,?,?,?)",
                (conv2_id, "group", grp2_id, user_id),
            )
            for uid in [user_id, carol_id]:
                role = "owner" if uid == user_id else "member"
                await db.execute("INSERT OR IGNORE INTO group_members(group_id,user_id,role) VALUES(?,?,?)",
                                 (grp2_id, uid, role))
                await db.execute("INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                                 (conv2_id, uid))
        else:
            grp2_id = eg2[0]
            c3 = await db.execute("SELECT id FROM conversations WHERE group_id=? LIMIT 1", (grp2_id,))
            r3 = await c3.fetchone()
            conv2_id = r3[0] if r3 else conv2_id
            await db.execute("INSERT OR IGNORE INTO conversation_participants(conversation_id,user_id) VALUES(?,?)",
                             (conv2_id, user_id))

        sales_msgs = [
            (carol_id, "carol", "user", "今天拜访了一个大客户，他们对我们的产品很感兴趣 🎯"),
            (user_id,  "user",  "user", "太好了！是哪家公司？需求是什么？"),
            (carol_id, "carol", "user", "是一家制造业公司，年营收 5 个亿，想要 SaaS 版本的 ERP"),
            (user_id,  "user",  "user", "这是个大单，预计金额多少？"),
            (carol_id, "carol", "user", "他们说预算有 200 万，但是想要定制化开发"),
            (user_id,  "user",  "user", "定制化的话，我们需要评估工作量，这周内给报价"),
            (carol_id, "carol", "user", "好的，他们还问了数据安全方面的问题，我没回答好"),
            (user_id,  "user",  "user", "这块我来准备材料，我们有 ISO 认证，这个很有说服力"),
            (carol_id, "carol", "user", "好，另外他们下周想来我们公司参观，你能接待吗？"),
            (user_id,  "user",  "user", "没问题，我来安排。让产品和技术也一起"),
            (carol_id, "carol", "user", "太好了，我去跟客户确认时间"),
            (user_id,  "user",  "user", "还有一点，这个客户有没有竞品接触？"),
            (carol_id, "carol", "user", "有，他们也在看 SAP，但觉得太贵了，我们有价格优势"),
            (user_id,  "user",  "user", "好，这个点要在方案里重点体现性价比"),
            (carol_id, "carol", "user", "收到！我去准备 PPT，需要你支持 demo 环节 😊"),
        ]
        n2 = await _insert_messages(db, conv2_id, sales_msgs, base_offset=120)
        result["sales_group"] = {"group_id": grp2_id, "conversation_id": conv2_id, "messages": n2}

        # ── 4. 私聊会话（用户 ↔ Alice / Bob / Carol）──────────────────────
        private_convs = []

        # 与 Alice 的私聊
        pc_alice = await _ensure_private_conv(db, user_id, alice_id)
        alice_msgs = [
            (alice_id, "alice", "user", "嗨！我是 Alice，产品这边有个需求想跟你对一下 😊"),
            (user_id,  "user",  "user", "好的，说吧～"),
            (alice_id, "alice", "user", "新版本的搜索结果页，我觉得展示逻辑要改一下，用户反馈不太好"),
            (user_id,  "user",  "user", "嗯，具体是哪里？是排序问题还是展示字段？"),
            (alice_id, "alice", "user", "主要是排序，用户希望最新的排在前面，而不是按相关度"),
            (user_id,  "user",  "user", "这个可以做，但需要后端配合加个参数，我先拉个需求评估"),
            (alice_id, "alice", "user", "好的，这周能排上吗？下周要给客户演示"),
            (user_id,  "user",  "user", "没问题，我今天就安排，周三前上线"),
            (alice_id, "alice", "user", "太棒了！感谢 🙏"),
        ]
        n3 = await _insert_messages(db, pc_alice, alice_msgs, base_offset=30)
        private_convs.append({"name": "Alice（产品经理）", "conversation_id": pc_alice, "messages": n3})

        # 与 Bob 的私聊
        pc_bob = await _ensure_private_conv(db, user_id, bob_id)
        bob_msgs = [
            (bob_id,  "bob",  "user", "老大，Redis 的申请单你审批一下，运维在等"),
            (user_id, "user", "user", "好，我看看……刚批了，你去运维那边确认一下配置"),
            (bob_id,  "bob",  "user", "收到！另外搜索优化我已经写了一半了，跑了个 benchmark，效果很好"),
            (user_id, "user", "user", "好厉害，具体数据呢？"),
            (bob_id,  "bob",  "user", "P99 从 3.2s 降到了 380ms，提升 8 倍，数据我等下发你"),
            (user_id, "user", "user", "这个数据要写进周报，下周客户来可以重点展示"),
            (bob_id,  "bob",  "user", "好的，我整理下图表，做成可视化的更直观"),
        ]
        n4 = await _insert_messages(db, pc_bob, bob_msgs, base_offset=50)
        private_convs.append({"name": "Bob（前端工程师）", "conversation_id": pc_bob, "messages": n4})

        # 与 Carol 的私聊
        pc_carol = await _ensure_private_conv(db, user_id, carol_id)
        carol_msgs = [
            (carol_id, "carol", "user", "老大，那个制造业客户今天回复了，他们下周二可以来"),
            (user_id,  "user",  "user", "好，我来安排接待，你发我一下他们的背景资料"),
            (carol_id, "carol", "user", "已发到你邮箱了，是一家做精密零件的企业，规模挺大的"),
            (user_id,  "user",  "user", "看了，200 万的预算如果能拿下来，今年 Q3 目标就差不多了"),
            (carol_id, "carol", "user", "对，我很有信心！他们对我们的 AI 功能特别感兴趣"),
            (user_id,  "user",  "user", "那我们到时候重点演示 Agent 这块，你提前准备下话术"),
            (carol_id, "carol", "user", "好的，另外价格方面你觉得有多少折扣空间？"),
            (user_id,  "user",  "user", "9 折可以，再低需要审批，但这个客户值得争取"),
            (carol_id, "carol", "user", "明白！我先按 95 折报，有空间再谈 😊"),
        ]
        n5 = await _insert_messages(db, pc_carol, carol_msgs, base_offset=20)
        private_convs.append({"name": "Carol（销售总监）", "conversation_id": pc_carol, "messages": n5})

        result["private_convs"] = private_convs

        # ── 5. Agent DM 会话（为所有 active Agent 创建会话并插入示例对话）─
        agents = await AgentStore.list_by_owner(user_id)
        agent_convs = []
        agent_demo_qa = {
            "default": [
                (user_id,  "user",      "user",      "你好，请介绍一下你自己"),
                ("agent",  "assistant", "assistant", "你好！我是你的 AI 助手 😊 我可以帮你回答问题、总结内容、协助写作等。有什么我可以帮到你的吗？"),
                (user_id,  "user",      "user",      "帮我翻译一下：Hello, how are you?"),
                ("agent",  "assistant", "assistant", "好的！「Hello, how are you?」的中文翻译是：**你好，你好吗？**\n\n这是一个常见的英语问候语，用于日常社交场合。"),
                (user_id,  "user",      "user",      "我们公司最近要做618大促，有什么建议？"),
                ("agent",  "assistant", "assistant", "618 大促建议 🎯\n\n**预热阶段（-7天）**\n• 发布预告内容，制造期待感\n• 提前开放预购/加购车\n\n**爆发阶段（当天）**\n• 限时秒杀 + 倒计时\n• 社群直播引流\n\n**延续阶段（+3天）**\n• 晒单裂变，UGC 内容\n• 复购优惠券推送\n\n需要帮你起草具体文案吗？"),
            ],
        }

        for agent in agents:
            if agent.get("status") == "deleted":
                continue
            agent_conv_id = await _ensure_agent_conv(db, user_id, agent["id"])
            # 选择演示对话模板
            qa_list = agent_demo_qa.get("default")
            # 替换 agent placeholder
            real_qa = []
            for (sid, stype, role, content) in qa_list:
                real_sid = agent["id"] if sid == "agent" else sid
                real_qa.append((real_sid, stype, role, content))
            n = await _insert_messages(db, agent_conv_id, real_qa, base_offset=10)
            agent_convs.append({
                "agent_name": agent["name"],
                "conversation_id": agent_conv_id,
                "messages": n,
            })

        result["agent_convs"] = agent_convs

        # ── 6. 朋友圈 ─────────────────────────────────────────────────────
        moments_data = [
            (alice_id, "🎉 新版本上线！我们的AI助手功能终于发布了，欢迎大家体验反馈！\n#产品发布 #AI助手", ["产品", "AI"]),
            (carol_id, "今天拜访了一个大客户，对方对我们的方案非常感兴趣，签单可能性很高！💼\n努力中……", ["销售", "客户"]),
            (bob_id,   "技术分享：用 Redis 缓存优化搜索响应时间，从 3s 降到 400ms，效果显著！🚀\n#技术 #性能优化", ["技术", "前端"]),
            (alice_id, "团队建设活动圆满结束！大家玩得很开心，团队凝聚力++💪\n感谢每一位小伙伴 ❤️", ["团队", "活动"]),
            (carol_id, "618 大促来临！我们的产品限时优惠 8 折，有需要的朋友抓紧联系我！🛒\n私信或电话都可以", ["促销", "618"]),
        ]
        cur = await db.execute("SELECT COUNT(*) FROM moments")
        if (await cur.fetchone())[0] < 3:
            for i, (author, content, tags) in enumerate(moments_data):
                await db.execute(
                    "INSERT INTO moments(id,author_id,content,tags,visibility,source,created_at) VALUES(?,?,?,?,?,?,?)",
                    (str(uuid.uuid4()), author, content, json.dumps(tags), "all", "user",
                     _now(offset_minutes=240 - i * 30)),
                )
        result["moments_created"] = len(moments_data)

        # ── 7. 广场帖子 ──────────────────────────────────────────────────
        plaza_data = [
            ("求购高品质服务器", "公司扩张，急需采购 20 台高性能服务器，预算 50 万，有货源的朋友请联系！", "求购", ["服务器", "采购", "求购"], bob_id),
            ("寻找 SaaS ERP 供应商", "我们是一家中型制造企业，需要定制化 ERP 系统，预算 200 万，有意合作请私信", "求购", ["ERP", "采购", "合作"], alice_id),
            ("AI 产品使用体验分享", "最近用了几款 AI 助手产品，分享一下横向对比，希望对大家有帮助 🤖", "技术交流", ["AI", "评测"], bob_id),
            ("618 招募代理商", "我司诚招全国代理，利润丰厚，支持培训，有意者请联系详谈 📞", "求职", ["代理", "商机"], carol_id),
            ("求购办公家具", "新办公室装修，需要采购办公桌椅 50 套，北京地区优先，价格合适可成交", "求购", ["家具", "采购", "求购"], alice_id),
            ("分享：如何做好客户跟进", "做了 5 年销售，总结了一套客户跟进方法论，欢迎交流学习 💡", "技术交流", ["销售", "干货"], carol_id),
            ("招聘：高级前端工程师", "我们是一家 AI 创业公司，诚招高级前端，薪资 30-50k，有意者投简历", "求职", ["招聘", "前端"], bob_id),
            ("需要采购营销推广服务", "公司年底要做一波品牌推广，预算 30 万，需要 PR + 社媒运营一站式服务", "求购", ["营销", "推广", "采购"], alice_id),
        ]
        cur = await db.execute("SELECT COUNT(*) FROM plaza_posts")
        if (await cur.fetchone())[0] < 5:
            for i, (title, content, category, tags, author) in enumerate(plaza_data):
                await db.execute(
                    "INSERT INTO plaza_posts(id,author_id,title,content,category,tags,source,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (str(uuid.uuid4()), author, title, content, category, json.dumps(tags), "user",
                     _now(offset_minutes=300 - i * 20)),
                )
        result["plaza_posts_created"] = len(plaza_data)

        await db.commit()

    result["tip"] = {
        "群聊总结演示": "打开「产品研发群（演示）」→ 发送 '@群聊总结Agent 请总结今天的讨论'",
        "销售线索演示": "广场 → 线索管理 → 选销售 Agent → 关键词填「采购,求购」→ 扫描",
        "运营文案演示": "朋友圈 → 运营 Agent 生成 → 输入主题 → 生成并发布",
        "私聊已创建": f"与 Alice/Bob/Carol 的私聊会话已生成（含真实对话内容）",
        "Agent会话": f"已为现有 {len(result.get('agent_convs', []))} 个 Agent 创建带历史消息的对话",
        "demo账号": "alice@demo.com / bob@demo.com / carol@demo.com，密码均为 demo1234",
    }
    return result


@router.post("/fix-agents")
async def fix_agent_tools(user_id: str = Depends(get_current_user_id)):
    """
    一键修复所有 Agent 的 tools_config，确保新工具权限（发朋友圈、发广场、群聊总结）已配置。
    同时更新 system_prompt 为最新版本。
    """
    from ..memory.agent_store import AgentStore
    from ..agent_templates import AGENT_TEMPLATES

    # 按关键词识别 Agent 类型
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


@router.delete("/clear")
async def clear_demo_data(user_id: str = Depends(get_current_user_id)):
    """清除演示数据（谨慎使用）。"""
    async with aiosqlite.connect(DB_PATH) as db:
        demo_emails = ("alice@demo.com", "bob@demo.com", "carol@demo.com")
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
