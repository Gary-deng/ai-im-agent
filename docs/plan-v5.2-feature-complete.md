# AI-IM 功能完善规划（V5.2 · Feature Complete）

## 文档定位

本版在 **V5.1（五模块架构 + Agent 核心）** 基础上，补全所有中/低优先级功能，
核心目标：**让销售 Agent、运营 Agent、群聊总结 Agent 可以被完整演示**，
同时将 Agent 配置体验提升至生产级别。

**必须解决的三个核心问题：**
1. 没有朋友圈 / 广场，销售和运营 Agent 无法展示其核心能力
2. 知识库文件上传在前端存在路径问题，Agent 配置需更深入
3. 群聊总结 Agent 模板缺失，群聊功能未实现

---

## 一、群聊总结 Agent（补回缺失功能）

### 1.1 背景

V4 实现了 `summarize_conversation` 工具，V5.1 的 ToolRegistry 也注册了该工具，
但创建向导中没有对应模板，且群聊本身未实现，导致该能力无法演示。

### 1.2 群聊总结 Agent 模板

```
模板名称：📋 群聊总结 Agent
描述：自动归纳群内讨论，生成结构化日报/周报，可绑定指定群聊
系统提示词：
  你是群聊内容总结助手。你的职责是：
  1. 提取群内关键讨论点、决策和待办事项
  2. 识别参与者立场和主要观点
  3. 生成结构化摘要（议题 / 结论 / 待办 / 提醒）
  4. 按日报格式输出，方便未读消息的成员快速了解

  输出格式：
  📌 今日要点（3-5条）
  ✅ 已决策事项
  🔄 待跟进事项（含责任人）
  ⚠️ 需要关注的问题

工具配置：
  - summarize_conversation: true（核心工具）
  - read_knowledge_base: false（不需要）
  
绑定模式：
  - 可绑定到指定群聊（在 Agent 配置中选择群列表）
  - 触发方式：群内 @Agent、定时触发（如每日 18:00）、手动在 DM 中发送指令
```

### 1.3 群聊功能设计（支撑总结 Agent）

```
groups 表（已有表结构，需实现业务逻辑）：
  - 创建群聊、邀请成员
  - 群内 @mention 触发 Agent
  - 群消息时间线（消息列表接口 + WebSocket 实时推送）
  
群 Agent 绑定：
  agents 表增加字段：
    bound_group_ids TEXT DEFAULT '[]'   -- Agent 可服务的群列表
    trigger_schedule TEXT DEFAULT ''    -- 定时触发 cron 表达式（如 "0 18 * * *"）
    trigger_mention  INTEGER DEFAULT 1  -- 是否响应 @mention
```

---

## 二、Agent 配置生产化

### 2.1 知识库上传问题修复

**当前问题：** 前端 `KbUploader` 调用 `api.upload()` 时路径正确，
但后端 `UPLOAD_DIR` 使用绝对路径 `D:/AI/ai-im-agent/data/uploads`，
新用户环境下此路径可能不存在且未自动创建。

**修复方案：**
```python
# backend/config.py - 改为相对路径
UPLOAD_DIR: str = "data/uploads"

# backend/api/kb_router.py - 确保目录存在
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
save_path = os.path.join(settings.UPLOAD_DIR, f"{kb_id}_{uuid.uuid4().hex[:8]}_{file.filename}")
```

**前端修复：** 上传后轮询文档状态（当前已有 `pollRef` 逻辑），
增加 toast 提示「文档上传成功，正在索引中…」

### 2.2 Agent 配置项深化

在现有基础上新增以下配置项：

```
【对话行为】
  - 最大对话轮次（超过后触发上下文压缩）
  - 回复风格：专业 / 友好 / 简洁（注入 system prompt 前缀）
  - 语言模式：中文优先 / 英文优先 / 跟随用户

【知识库高级】
  - 检索策略：相似度阈值（0.0-1.0，低于此值不引用）
  - 是否展示引用来源（「来自：文档名 · 第X块」）
  - 最大引用条数（默认3条）

【触发与权限】
  - 绑定群聊列表（多选，群聊总结 Agent 专用）
  - 定时触发（cron 表达式 + 时区）
  - 每日调用预算（超出后回复固定提示语）

【回复限制】
  - 敏感词黑名单（逗号分隔，命中则拒绝回复）
  - 最大回复长度
  - 强制结尾免责声明（可选）
```

### 2.3 Agent 分析面板（新增）

在 Agent 详情 Tab 增加「📊 分析」Tab：

```
今日数据：
  调用次数 | 平均延迟 | 好评率 | KB 命中率

最近7天趋势图（折线图，用 ASCII 图或简单 SVG）：
  - 每日调用量
  - 平均延迟变化
  - 用户反馈分布

工具使用分布：
  - 各工具被调用次数（柱状）
  
热点问题 TOP5：
  - 最近被问最多的关键词（从 user_message 提取）
```

### 2.4 Agent 提示词调试工具（新增）

在配置 Tab 增加「🧪 测试提示词」按钮：
- 弹出 Playground 面板
- 用户输入测试消息
- Agent 实时响应（走真实 Harness Loop）
- 显示工具调用链 + 耗时

---

## 三、朋友圈（完整实现）

### 3.1 数据模型

```sql
CREATE TABLE moments (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,       -- 发布者（人 or Agent）
    created_by  TEXT NOT NULL DEFAULT 'user', -- user | agent
    agent_id    TEXT,               -- 若 Agent 发布，记录来源 Agent
    content     TEXT NOT NULL,      -- 正文
    images      TEXT DEFAULT '[]',  -- 图片 URL 数组（JSON）
    visibility  TEXT DEFAULT 'friends', -- friends | self | all
    like_count  INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE moment_comments (
    id          TEXT PRIMARY KEY,
    moment_id   TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE moment_likes (
    moment_id   TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    PRIMARY KEY (moment_id, user_id)
);
```

### 3.2 后端 API

```
POST   /moments               发布朋友圈（文字 + 图片）
GET    /moments               获取好友动态列表（分页）
GET    /moments/my            我的朋友圈
DELETE /moments/{id}          删除（仅本人）
POST   /moments/{id}/like     点赞 / 取消点赞
POST   /moments/{id}/comments 发评论
GET    /moments/{id}/comments 获取评论列表
```

### 3.3 运营 Agent 朋友圈集成

```
运营 Agent 工具：
  publish_moment（require_approval=True）
    - 参数：content（文案）、visibility（可见范围）
    - 执行前写 agent_pending_actions
    - 用户确认后实际 INSERT moments 表
    - 写 agent_audit_logs（content_hash + 操作者）

定时发布流程：
  1. 运营 Agent 的 trigger_schedule 触发（后台 cron 任务）
  2. Agent Loop 生成文案草稿
  3. 写入 pending_actions（action_type=publish_moment）
  4. WebSocket 推送「待确认」通知
  5. 用户在朋友圈 Tab 或 Agent DM 中确认
  6. 写入 moments 表 + 审计日志
```

### 3.4 前端 MomentsRoute（完整实现）

```
朋友圈主视图：
  - 好友动态列表（图文 + 点赞 + 评论）
  - 发布按钮 → 图文编辑弹窗（文字 + 图片上传）
  - Agent 发布的内容有「🤖 AI生成」角标

运营 Agent 发布面板（仅 Agent 所有者可见）：
  - 「待发布草稿」列表（来自 pending_actions）
  - 每条显示：预览文案 + 计划发布时间 + 确认/修改/拒绝
```

---

## 四、广场（完整实现）

### 4.1 数据模型

```sql
CREATE TABLE plaza_posts (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    title       TEXT,
    content     TEXT NOT NULL,
    tags        TEXT DEFAULT '[]',   -- 话题标签（JSON 数组）
    images      TEXT DEFAULT '[]',
    view_count  INTEGER DEFAULT 0,
    like_count  INTEGER DEFAULT 0,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE plaza_subscriptions (
    user_id     TEXT NOT NULL,
    keyword     TEXT NOT NULL,        -- 订阅关键词
    PRIMARY KEY (user_id, keyword)
);

-- 销售 Agent 线索记录
CREATE TABLE sales_leads (
    id          TEXT PRIMARY KEY,
    agent_id    TEXT NOT NULL,
    post_id     TEXT NOT NULL,        -- 触发线索的广场帖子
    target_user_id TEXT NOT NULL,     -- 潜在客户
    lead_card   TEXT NOT NULL,        -- JSON：分析摘要 + 建议话术
    status      TEXT DEFAULT 'pending', -- pending | approved | sent | rejected
    action_id   TEXT,                 -- 关联 agent_pending_actions.id
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### 4.2 后端 API

```
POST   /plaza/posts           发帖
GET    /plaza/posts           信息流（按时间/热度，支持关键词过滤）
GET    /plaza/posts/{id}      帖子详情
POST   /plaza/subscribe       订阅关键词
GET    /plaza/subscriptions   我的订阅关键词
GET    /plaza/leads           销售线索列表（仅 Agent 所有者）
```

### 4.3 销售 Agent 广场集成

```
销售 Agent 工具：
  plaza_search（可直接执行）
    - 扫描广场，根据订阅关键词 + Agent 配置的目标话题匹配帖子
    - 返回：帖子内容、作者信息、匹配程度评分

  build_lead_card（可直接执行）
    - 分析帖子内容，生成线索卡片：
        {
          "target": "用户昵称",
          "reason": "帖子提到「求推荐SaaS工具」，属于目标客户",
          "draft_message": "您好，我们有相关产品方案，方便简单聊一下吗？",
          "confidence": 0.87
        }

  send_private_message（require_approval=True）
    - 生成草稿后写 pending_actions
    - 用户在广场「线索」Tab 或 Agent DM 中确认
    - 确认后发私信 + 写审计日志

销售 Agent 触发方式：
  - 手动触发：在 Agent DM 中发「扫描广场」
  - 定时触发：每天定时扫描新帖（cron）
```

### 4.4 前端 PlazaRoute（完整实现）

```
广场主视图：
  - 信息流（按时间排序，支持话题标签筛选）
  - 发帖按钮（文字 + 图片）
  - 关键词订阅管理

「线索」子 Tab（仅有销售 Agent 的用户可见）：
  - 线索卡片列表（每条显示：目标用户 + 触发帖子 + 建议话术）
  - 每条操作：✓ 确认发送 / ✗ 拒绝 / 👁 查看原帖
  - 已发送的线索有时间戳 + 状态标记
```

---

## 五、私聊（用户↔用户）

### 5.1 数据模型

```sql
-- conversations 表已支持 type=private，需要完善查询逻辑
-- 新增：未读数统计
CREATE VIEW IF NOT EXISTS conversation_unread AS
SELECT 
    cp.conversation_id,
    cp.user_id,
    COUNT(m.id) as unread_count
FROM conversation_participants cp
LEFT JOIN messages m 
    ON m.conversation_id = cp.conversation_id
    AND m.created_at > COALESCE(cp.last_read_at, '1970-01-01')
    AND m.sender_id != cp.user_id
GROUP BY cp.conversation_id, cp.user_id;
```

### 5.2 后端 API

```
POST   /conversations/private   创建私聊（传对方 user_id，已有则返回）
GET    /conversations           获取我的所有会话列表（含未读数）
GET    /conversations/{id}/messages  获取会话消息（分页）
POST   /conversations/{id}/read      标记已读
```

### 5.3 前端改造

```
消息 Tab 会话列表：
  - 区分 Agent DM / 用户私聊 / 群聊
  - 显示未读数角标
  - 点击联系人 → 自动创建私聊会话
  
联系人 Tab 用户列表：
  - 点击用户 → 「发消息」按钮 → 创建私聊跳转
```

---

## 六、群聊

### 6.1 数据模型

```sql
-- groups / group_members 表已有，需要实现业务逻辑
-- 新增：群 Agent 绑定
ALTER TABLE agents ADD COLUMN bound_group_ids TEXT DEFAULT '[]';
ALTER TABLE agents ADD COLUMN trigger_schedule TEXT DEFAULT '';
ALTER TABLE agents ADD COLUMN trigger_mention  INTEGER DEFAULT 1;
```

### 6.2 后端 API

```
POST   /groups                    创建群聊
GET    /groups                    我的群列表
POST   /groups/{id}/members       邀请成员
DELETE /groups/{id}/members/{uid} 移除成员
GET    /groups/{id}/messages      群消息列表
POST   /groups/{id}/bind-agent    绑定 Agent 到群
```

### 6.3 群内 @Agent 触发机制

```
WebSocket 处理逻辑（ws_handler.py）：
  接收群消息时解析 @mention：
    if "@AgentName" in message:
        agent = lookup_agent_by_name(agent_name, group_id)
        if agent and agent.trigger_mention:
            await run_agent(
                session_id=group_conversation_id,
                agent_id=agent.id,
                message=message,
                ...
            )
```

---

## 七、语音消息

### 7.1 前端

```
InputArea 改造：
  - 「🎤 按住说话」按钮
  - 长按录音（MediaRecorder API）
  - 松开发送 → 上传 audio blob → POST /media/upload
  - 在消息气泡中显示：▶ 播放按钮 + 时长 + 转写文本（异步显示）

语音消息气泡：
  <VoiceMessageBubble>
    [▶ 播放]  0:05  「转写文本在这里」
```

### 7.2 后端

```
POST   /media/upload     接受 audio/webm 文件，返回 url + duration
       → 写 messages 表（content_type=audio，payload 含 url + duration_ms）
       → 异步触发转写占位（当前 mock：transcript = "[语音转写待接入ASR]"）
       → 真实 ASR 可接入 OpenAI Whisper API

ASR 后台任务（异步）：
  if OPENAI_API_KEY:
      transcript = await whisper_transcribe(audio_url)
  else:
      transcript = "[语音转写占位，接入 Whisper API 后自动填充]"
  UPDATE messages SET payload = json_set(payload, '$.transcript', transcript)
  WebSocket 推送转写结果给接收方
```

---

## 八、其他补全项

### 8.1 用户个人资料编辑

```
PUT /users/me
  body: { nickname, avatar_url, bio }

前端：
  左侧导航栏底部头像点击 → 弹出个人资料编辑弹窗
  支持昵称修改 + 头像 URL 设置
```

### 8.2 Agent 每日调用配额控制

```python
# backend/harness/agent_loop.py 入口添加：
async def check_quota(agent_id: str) -> bool:
    """检查今日调用次数是否超出预算。"""
    today = datetime.now().strftime("%Y-%m-%d")
    count = await AgentStore.get_today_call_count(agent_id, today)
    agent = await AgentStore.get(agent_id)
    budget = agent.get("daily_call_budget", 200)
    if budget == -1:
        return True  # 无限制
    return count < budget

# 超出配额时返回固定提示，不调用 LLM：
if not await check_quota(agent_id):
    reply = f"「{agent_cfg['name']}」今日调用已达上限（{budget}次），请明天再试或联系管理员调整配额。"
```

### 8.3 待确认任务定时过期清理

```python
# backend/tasks/scheduler.py（新增）
import asyncio
from ..memory.pending_store import PendingStore

async def run_periodic_cleanup(interval_seconds: int = 300):
    """每5分钟清理过期 pending_actions。"""
    while True:
        try:
            expired_count = await PendingStore.expire_overdue()
            if expired_count > 0:
                print(f"[Scheduler] 清理 {expired_count} 条过期待确认任务")
        except Exception as e:
            print(f"[Scheduler] 清理失败: {e}")
        await asyncio.sleep(interval_seconds)

# main.py startup 中启动：
@app.on_event("startup")
async def on_startup():
    await init_db()
    asyncio.create_task(run_periodic_cleanup())
```

### 8.4 KB 删除后向量同步清理

```python
# backend/api/kb_router.py 删除文档时同步清理向量
@router.delete("/{kb_id}/documents/{doc_id}")
async def delete_document(...):
    doc = await KbStore.get_document(doc_id)
    # 删除物理文件
    if doc and os.path.exists(doc["file_url"]):
        os.remove(doc["file_url"])
    # 删除 DB 记录（chunks + document）
    await KbStore.delete_document(doc_id)
    # 同步清理向量（当前 SQLite 存储，直接删 chunks 即可）
    # 未来迁移 pgvector/Qdrant 时在此处调用向量库删除 API
```

### 8.5 联网搜索工具实现

```python
# backend/tools/web_search_tool.py（新增）
import httpx

async def web_search(query: str, max_results: int = 3) -> str:
    """
    调用搜索 API（优先 Serper.dev，其次 DuckDuckGo 公开 API）。
    无 API Key 时返回 mock 结果。
    """
    from ..config import settings
    if not getattr(settings, "SERPER_API_KEY", ""):
        return json.dumps([{
            "title": f"[Mock] 关于「{query}」的搜索结果",
            "url": "https://example.com",
            "snippet": "（联网搜索未配置 SERPER_API_KEY，返回 mock 数据）"
        }])
    
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": settings.SERPER_API_KEY},
            json={"q": query, "num": max_results}
        )
        results = resp.json().get("organic", [])
    return json.dumps([
        {"title": r["title"], "url": r["link"], "snippet": r["snippet"]}
        for r in results[:max_results]
    ], ensure_ascii=False)

# .env.example 新增：
# SERPER_API_KEY=       # 可选，联网搜索（申请地址：serper.dev）
```

---

## 九、Agent 调用日志 UI 修复

**当前问题：** Agent 详情「日志」Tab 调用的是 `/eval/logs`（全局日志），
未按 agent_id 过滤，导致显示的不是该 Agent 的日志。

**修复：**
```
GET /agents/{agent_id}/logs?limit=20&offset=0
→ SELECT * FROM agent_invocation_logs WHERE agent_id = ? ORDER BY created_at DESC
```

前端 AgentRoute 的 `fetchLogs(agentId)` 改为调用上述接口。

---

## 十、实施阶段（V5.2 拆分）

| Sprint | 内容 | 预计工作量 |
|--------|------|-----------|
| **S1（基础补全）** | KB上传修复、Agent配额、定时清理、向量删除、日志UI修复 | 1天 |
| **S2（社交功能）** | 私聊（用户↔用户）、用户资料编辑、联网搜索 | 1.5天 |
| **S3（群聊）** | 群聊创建/消息/成员 + @Agent触发 + 群聊总结Agent模板 | 2天 |
| **S4（朋友圈）** | 完整朋友圈 + 运营Agent发布流程 + 前端UI | 2天 |
| **S5（广场）** | 广场信息流 + 销售Agent线索扫描 + 线索确认流程 + 前端UI | 2天 |
| **S6（语音）** | 录音上传 + 语音气泡 + Whisper转写占位 | 1.5天 |
| **S7（Agent深化）** | 分析面板 + Playground + 配置项深化 + 群绑定 | 2天 |

---

## 十一、「杀手级 Demo」路径更新（V5.2 版）

**完整演示路径（覆盖全部 Agent 类型）：**

### 路径 A：群聊总结 Agent
1. 创建群聊「产品讨论群」，邀请2-3位成员（demo 账号）
2. 群内发送几条讨论消息
3. @总结助手 → Agent 调用 `summarize_conversation` → 输出结构化日报
4. 展示调用日志（工具链 + 延迟）

### 路径 B：运营 Agent 朋友圈发布
1. 创建「运营助手」Agent，设置品牌调性提示词
2. 在 Agent DM 中发「帮我生成一条关于新品发布的朋友圈文案」
3. Agent 生成草稿 → 写入 pending_actions → 前端收到确认通知
4. 在朋友圈「待发布」区查看草稿 → 点击「确认发布」
5. 朋友圈出现该内容，标注「🤖 AI生成」角标 + 审计记录

### 路径 C：销售 Agent 线索发现
1. 在广场发一帖「求推荐 CRM 工具，目前团队30人」
2. 切换账号登录，进入销售 Agent DM，发「扫描广场新线索」
3. Agent 调用 `plaza_search` → `build_lead_card` → 生成线索卡片
4. 写入 pending_actions（发私信需人工确认）
5. 广场「线索」Tab 显示线索卡片，点击「确认发送」
6. 目标用户收到私信，销售 Agent 记入审计日志

这三条路径串联展示了：**Harness 工程 + 动态工具 + 人工闸门合规 + 可观测性**，
完整覆盖「Agent 开发工程师」岗位考察的全部核心能力。

---

**本 Plan 文件路径**：`D:\AI\ai-im-agent\docs\plan-v5.2-feature-complete.md`  
**前置依赖**：V5.1 代码库完整可运行  
**执行原则**：按 Sprint 顺序，每个 Sprint 完成后可独立 Demo，不阻塞整体演示流程
