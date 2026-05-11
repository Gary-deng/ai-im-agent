# AI-IM 生产级产品规划（第五版修订版 V5.1 · 技术设计补全）

## 文档定位

本版是 **V5 的技术修订版**，战略愿景与产品形态与 V5 完全一致（五大模块、企业微信式智能机器人、Harness 工程范式），重点补全 V5 遗留的三类缺陷：

1. **数据模型缺失** — 补充完整的数据库表结构（Agent 配置、知识库、调用日志等）
2. **Harness 动态化未设计** — 明确「Agent 配置 → 运行时工具集」的绑定机制
3. **产品边界模糊** — 补充知识库 Pipeline、销售 Agent 人工闸门、Agent 联系人边界情况

> V5 的战略层（五大模块、对标参照、分期规划 P0→P4）保持不变，请与本文件一起阅读。

---

## 一、完整数据模型

### 1.1 用户与账号

```sql
-- 用户表
CREATE TABLE users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       TEXT UNIQUE,
    phone       TEXT UNIQUE,
    nickname    TEXT NOT NULL,
    avatar_url  TEXT,
    bio         TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- JWT Refresh Token 黑名单（登出/轮换时写入）
CREATE TABLE refresh_token_revocations (
    jti         TEXT PRIMARY KEY,   -- JWT ID (uuid)
    revoked_at  TIMESTAMPTZ DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL
);
```

### 1.2 关系与群

```sql
-- 好友关系（双向确认）
CREATE TABLE friendships (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id),
    friend_id   UUID NOT NULL REFERENCES users(id),
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | accepted | blocked
    created_at  TIMESTAMPTZ DEFAULT now(),
    UNIQUE(user_id, friend_id)
);

-- 群
CREATE TABLE groups (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    owner_id    UUID NOT NULL REFERENCES users(id),
    avatar_url  TEXT,
    max_members INT DEFAULT 200,
    invite_link TEXT UNIQUE,
    created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE group_members (
    group_id    UUID NOT NULL REFERENCES groups(id),
    user_id     UUID NOT NULL REFERENCES users(id),
    role        TEXT NOT NULL DEFAULT 'member', -- owner | admin | member
    joined_at   TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (group_id, user_id)
);
```

### 1.3 会话与消息

```sql
-- 会话（私聊 / 群聊 / Agent 私聊）
CREATE TABLE conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    type            TEXT NOT NULL,        -- private | group | agent_dm
    peer_user_id    UUID REFERENCES users(id),    -- type=private 时有效
    group_id        UUID REFERENCES groups(id),   -- type=group 时有效
    agent_id        UUID REFERENCES agents(id),   -- type=agent_dm 时有效
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE conversation_participants (
    conversation_id UUID NOT NULL REFERENCES conversations(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    last_read_at    TIMESTAMPTZ,
    is_pinned       BOOLEAN DEFAULT FALSE,
    is_muted        BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (conversation_id, user_id)
);

-- 消息
CREATE TABLE messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id),
    sender_id       UUID,                -- NULL 表示系统消息
    sender_type     TEXT NOT NULL DEFAULT 'user',   -- user | agent | system
    content_type    TEXT NOT NULL,       -- text | image | audio | emoji_sticker | system
    payload         JSONB NOT NULL,
    -- payload 结构说明：
    -- text:          { "text": "消息正文" }
    -- image:         { "url": "...", "thumbnail_url": "...", "width": 800, "height": 600 }
    -- audio:         { "url": "...", "duration_ms": 3200, "transcript": "转写文本（异步填充）" }
    -- emoji_sticker: { "sticker_id": "...", "url": "..." }
    -- system:        { "event": "member_joined", "actor_id": "...", "target_id": "..." }
    is_deleted      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_messages_conv_created ON messages(conversation_id, created_at DESC);
```

### 1.4 Agent 配置（核心新增）

```sql
-- Agent 主表
CREATE TABLE agents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        UUID NOT NULL REFERENCES users(id),
    name            TEXT NOT NULL,
    avatar_url      TEXT,
    description     TEXT,
    welcome_message TEXT,

    -- Harness 配置
    system_prompt   TEXT NOT NULL DEFAULT '',
    model_id        TEXT NOT NULL DEFAULT 'gpt-4o-mini',  -- 每个 Agent 独立模型
    temperature     NUMERIC(3,2) DEFAULT 0.20,
    max_tokens      INT DEFAULT 700,

    -- 工具权限（JSONB 勾选表，key=工具名，value=权限级别）
    -- 示例：{"read_history": true, "send_message": "require_approval", "publish_moment": false}
    tools_config    JSONB NOT NULL DEFAULT '{}',

    -- 知识库绑定（多个 kb_id 数组）
    kb_ids          JSONB NOT NULL DEFAULT '[]',   -- ["kb_uuid1", "kb_uuid2"]
    kb_top_k        INT DEFAULT 3,
    kb_must_cite    BOOLEAN DEFAULT FALSE,          -- 是否强制引用 KB，拒绝 KB 外回答

    -- 联网搜索
    web_search_enabled  BOOLEAN DEFAULT FALSE,
    web_search_quota    INT DEFAULT 20,             -- 每日最大搜索次数
    web_search_domains  JSONB DEFAULT '[]',          -- 白名单域名

    -- 运行控制
    daily_call_budget   INT DEFAULT 200,            -- 每日最大调用次数（-1=无限）
    visibility          TEXT DEFAULT 'private',     -- private | group_ids | org
    visible_to_groups   JSONB DEFAULT '[]',

    -- 生命周期
    status          TEXT NOT NULL DEFAULT 'active', -- active | paused | deleted
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- 知识库（每个 KB 独立，可被多个 Agent 共享）
CREATE TABLE knowledge_bases (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id    UUID NOT NULL REFERENCES users(id),
    name        TEXT NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- KB 文档（每个上传文件是一条记录）
CREATE TABLE kb_documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    kb_id           UUID NOT NULL REFERENCES knowledge_bases(id),
    filename        TEXT NOT NULL,
    file_type       TEXT NOT NULL,         -- pdf | docx | txt | md
    file_url        TEXT NOT NULL,         -- 对象存储 URL
    file_size_bytes BIGINT,
    status          TEXT NOT NULL DEFAULT 'pending',
    -- pending → parsing → chunking → embedding → ready | failed
    chunk_count     INT,
    error_msg       TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    indexed_at      TIMESTAMPTZ
);

-- KB 文本块（向量化后的最小检索单元）
-- 实际向量存储在 pgvector 或 Chroma 中，此表存元数据
CREATE TABLE kb_chunks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doc_id      UUID NOT NULL REFERENCES kb_documents(id),
    kb_id       UUID NOT NULL,
    chunk_index INT NOT NULL,
    content     TEXT NOT NULL,          -- 原始文本
    token_count INT,
    vector_id   TEXT,                   -- 向量库中的对应 ID（外键到向量库）
    created_at  TIMESTAMPTZ DEFAULT now()
);
```

### 1.5 Agent 调用日志（可观测性）

```sql
-- Agent 每次被调用的完整记录（替代 V4 的 turn_logs，扩展为 per-Agent）
CREATE TABLE agent_invocation_logs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id            UUID NOT NULL REFERENCES agents(id),
    conversation_id     UUID NOT NULL REFERENCES conversations(id),
    user_id             UUID NOT NULL REFERENCES users(id),

    -- 路由信息（保留 V4 混合路由的可观测能力）
    route               TEXT,           -- fast_path | agent_loop
    intent              TEXT,
    classifier_confidence NUMERIC(4,3),

    -- 内容
    user_message        TEXT NOT NULL,
    agent_reply         TEXT,
    tools_called        JSONB DEFAULT '[]',   -- 工具调用列表及参数快照
    kb_chunks_used      JSONB DEFAULT '[]',   -- 检索到的 chunk id 列表

    -- 质量指标
    total_latency_ms    INT,
    prompt_tokens       INT,
    completion_tokens   INT,
    user_feedback       TEXT,           -- good | bad | retry | NULL

    created_at          TIMESTAMPTZ DEFAULT now()
);

-- 待人工确认的 Agent 行动（销售/运营 Agent 的闸门队列）
CREATE TABLE agent_pending_actions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL REFERENCES agents(id),
    invocation_id   UUID REFERENCES agent_invocation_logs(id),
    action_type     TEXT NOT NULL,      -- send_message | publish_moment | publish_plaza
    payload         JSONB NOT NULL,     -- 待执行的完整参数
    status          TEXT NOT NULL DEFAULT 'pending',
    -- pending | approved | rejected | expired | executed
    expires_at      TIMESTAMPTZ NOT NULL,   -- 超时后自动 expired，不再执行
    reviewed_by     UUID REFERENCES users(id),
    reviewed_at     TIMESTAMPTZ,
    review_note     TEXT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- 内容审计日志（Agent 代发内容的全记录，合规必备）
CREATE TABLE agent_audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id        UUID NOT NULL,
    action_id       UUID REFERENCES agent_pending_actions(id),
    content_hash    TEXT NOT NULL,      -- SHA-256 of actual content sent
    content_preview TEXT,              -- 前 200 字预览
    model_version   TEXT,
    prompt_hash     TEXT,              -- system prompt 的 hash，定位版本
    actor           TEXT NOT NULL,     -- 'agent' | 'user'（确认人）
    executed_at     TIMESTAMPTZ DEFAULT now()
);
```

---

## 二、Harness 运行时动态化设计

### 2.1 问题回顾

V4 的 `TOOL_SCHEMAS` 是在 `agent_loop.py` 中硬编码的静态列表，所有会话共用同一套工具。  
V5.1 需要：**不同 Agent 根据自己的 `tools_config` 和 `kb_ids` 动态组装专属工具集**。

### 2.2 动态工具注册接口

```python
# backend/harness/tool_registry.py

from dataclasses import dataclass, field
from typing import Callable, Awaitable, Any

@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict          # OpenAI function call schema
    handler: Callable[..., Awaitable[Any]]
    permission_key: str       # 对应 agents.tools_config 中的 key
    require_approval: bool = False  # True = 写入 agent_pending_actions 而非直接执行


# 全局工具注册表（启动时注册所有可用工具）
_REGISTRY: dict[str, ToolSpec] = {}

def register_tool(spec: ToolSpec):
    _REGISTRY[spec.name] = spec

def get_tool(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)
```

```python
# backend/harness/tool_assembler.py

from .tool_registry import _REGISTRY, ToolSpec
from ..models.agent_config import AgentConfig

def assemble_tools(agent: AgentConfig) -> list[dict]:
    """
    根据 Agent 配置，从全局注册表中筛选出该 Agent 有权限使用的工具，
    返回 OpenAI tool_schemas 格式的列表。
    """
    tools_config: dict = agent.tools_config  # {"read_history": True, "send_message": "require_approval", ...}
    assembled = []

    for tool_name, spec in _REGISTRY.items():
        perm = tools_config.get(spec.permission_key)
        if not perm:
            continue  # 未开启

        tool_def = {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            }
        }
        assembled.append(tool_def)

    # 如果 Agent 绑定了知识库，注入 search_knowledge_base 工具
    if agent.kb_ids:
        assembled.append(_make_kb_search_schema(agent.kb_ids, agent.kb_top_k))

    # 如果开启了联网搜索，注入 web_search 工具
    if agent.web_search_enabled:
        assembled.append(_WEB_SEARCH_SCHEMA)

    return assembled


def _make_kb_search_schema(kb_ids: list[str], top_k: int) -> dict:
    return {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": f"在知识库中检索相关信息（top_k={top_k}）。当用户提问需要具体业务知识时必须调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词或问题"},
                },
                "required": ["query"]
            }
        }
    }
```

### 2.3 Agent Loop 加载配置

```python
# backend/harness/agent_loop.py（修订版关键改动）

async def run_agent(
    session_id: str,
    user_id: str,
    message: str,
    ws_send,
    eval_logger,
    agent_id: str | None = None,   # ← 新增：指定是哪个 Agent
) -> str:
    # 加载 Agent 配置（无 agent_id 则使用平台默认系统 Agent）
    agent_cfg = await AgentConfigStore.get(agent_id) if agent_id else DEFAULT_AGENT_CONFIG

    # 动态组装该 Agent 的工具集
    tool_schemas = assemble_tools(agent_cfg)

    # 构建 System Prompt = Agent 自定义 prompt + Skill 描述 + KB 引用指令
    system_prompt = _build_system_prompt(agent_cfg)

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"历史上下文:\n{context or '无'}\n\n当前消息:\n{message}"},
    ]
    # ... 其余 Agent Loop 逻辑不变（工具调用、流式输出、eval 日志）...


def _build_system_prompt(agent: AgentConfig) -> str:
    parts = [agent.system_prompt]

    if agent.kb_ids and agent.kb_must_cite:
        parts.append(
            "\n\n【知识库引用规则】\n"
            "- 你只能回答知识库中有依据的内容。\n"
            "- 如果检索结果无相关信息，请明确告知用户你不知道，不要编造。\n"
            "- 回答时在末尾注明引用来源（文档名 + 段落编号）。"
        )

    if agent.web_search_enabled:
        parts.append(
            "\n\n【联网搜索规则】\n"
            f"- 仅在知识库无法回答时调用 web_search。\n"
            f"- 每日搜索配额：{agent.web_search_quota} 次。"
        )

    return "\n".join(parts)
```

### 2.4 工具执行：需审批工具的处理路径

```python
# backend/harness/tool_runner.py

async def run_tool(
    name: str,
    args: dict,
    agent_id: str,
    invocation_id: str,
) -> str:
    spec = get_tool(name)
    if not spec:
        return f"ERROR: 未知工具 {name}"

    if spec.require_approval:
        # 不直接执行，写入待审批队列，返回占位回复
        action_id = await PendingActionStore.enqueue(
            agent_id=agent_id,
            invocation_id=invocation_id,
            action_type=name,
            payload=args,
            expires_in_seconds=86400,  # 24 小时过期
        )
        return f"ACTION_PENDING:{action_id} 操作已提交，等待人工确认后执行。"

    # 直接执行
    return await spec.handler(**args)
```

---

## 三、知识库 Pipeline 详细设计

### 3.1 支持的文件格式

| 格式 | 解析方案 | 备注 |
|------|---------|------|
| `.txt` / `.md` | 直接读取 | 无需额外依赖 |
| `.pdf` | `pdfplumber` | 支持文字型 PDF；图片型 PDF 需 OCR（后续迭代） |
| `.docx` | `python-docx` | 提取段落与表格文本 |

```python
# backend/kb/document_parser.py

import pdfplumber
from docx import Document as DocxDocument

def parse_document(file_path: str, file_type: str) -> str:
    if file_type in ("txt", "md"):
        with open(file_path, encoding="utf-8") as f:
            return f.read()

    elif file_type == "pdf":
        texts = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    texts.append(t)
        return "\n\n".join(texts)

    elif file_type == "docx":
        doc = DocxDocument(file_path)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

    raise ValueError(f"不支持的文件类型: {file_type}")
```

### 3.2 Chunking 策略（固定大小 + 重叠）

```python
# backend/kb/chunker.py

from typing import Generator

CHUNK_SIZE = 512    # tokens（近似为字符数 * 0.6，英文按 token 算）
CHUNK_OVERLAP = 64  # 前后重叠 token 数，避免语义在边界截断

def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> Generator[str, None, None]:
    """
    按字符数切分（粗略 token 估算：中文 1 char ≈ 1 token，英文 1 word ≈ 1.3 tokens）。
    实际生产建议改用 tiktoken 精确计算。
    """
    step = chunk_size - overlap
    start = 0
    while start < len(text):
        end = start + chunk_size
        yield text[start:end]
        start += step
```

**为什么选固定大小 + 重叠：**
- 实现简单，对 FAQ / SOP / 政策类文档效果好
- 重叠保证跨块的关键信息不丢失
- 后续可升级为语义分段（按句号/标题切分），无需改接口

### 3.3 Embedding 模型选择

```python
# backend/kb/embedder.py

from openai import AsyncOpenAI

EMBEDDING_MODEL = "text-embedding-3-small"   # 1536 维，性价比优于 ada-002
# 国内兼容方案：通过 OPENAI_BASE_URL 指向国内代理或使用 BAAI/bge-m3（本地）

client = AsyncOpenAI()

async def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量 Embedding，每次最多 2048 个文本。"""
    response = await client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts,
    )
    return [item.embedding for item in response.data]
```

### 3.4 向量存储与检索

**开发环境**：ChromaDB（本地文件）  
**生产环境**：pgvector（PostgreSQL 扩展，避免引入额外中间件）

```python
# backend/kb/retriever.py

import chromadb

_client = chromadb.PersistentClient(path="data/chroma")

def get_collection(kb_id: str):
    return _client.get_or_create_collection(name=f"kb_{kb_id}")

async def search(kb_ids: list[str], query: str, top_k: int = 3) -> list[dict]:
    """跨多个知识库检索，合并结果后按相关性排序。"""
    query_vec = (await embed_texts([query]))[0]
    results = []
    for kb_id in kb_ids:
        col = get_collection(kb_id)
        r = col.query(query_embeddings=[query_vec], n_results=top_k)
        for doc, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
            results.append({
                "content": doc,
                "source": meta.get("source", ""),
                "chunk_index": meta.get("chunk_index", 0),
                "score": 1 - dist,   # Chroma 返回 L2 距离，转为相似度
            })

    # 按相似度降序，取全局 top_k
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
```

### 3.5 异步索引 Pipeline（状态机）

文档上传后，通过后台任务完成索引，状态流转：

```
pending → parsing → chunking → embedding → ready
                  ↘ failed（任意阶段出错）
```

```python
# backend/kb/pipeline.py（后台任务，由 Celery 或 asyncio 任务调度）

async def index_document(doc_id: str):
    await KbDocumentStore.set_status(doc_id, "parsing")
    try:
        doc = await KbDocumentStore.get(doc_id)
        raw_text = parse_document(doc.local_path, doc.file_type)

        await KbDocumentStore.set_status(doc_id, "chunking")
        chunks = list(chunk_text(raw_text))

        await KbDocumentStore.set_status(doc_id, "embedding")
        vectors = await embed_texts(chunks)

        col = get_collection(doc.kb_id)
        col.add(
            ids=[f"{doc_id}_{i}" for i in range(len(chunks))],
            embeddings=vectors,
            documents=chunks,
            metadatas=[{"source": doc.filename, "chunk_index": i} for i in range(len(chunks))],
        )

        await KbDocumentStore.set_status(doc_id, "ready", chunk_count=len(chunks))
    except Exception as e:
        await KbDocumentStore.set_status(doc_id, "failed", error_msg=str(e))
```

---

## 四、销售 Agent 人工确认闸门（完整设计）

### 4.1 设计目标

销售 Agent 发现潜在客户后，**不得自动对外发私信**，必须经过用户点击确认后方可执行。核心诉求：合规 + 可审计 + 防误发。

### 4.2 完整时序

```
广场触发扫描（Celery Beat）
   ↓
Sales Agent Agent Loop
   ↓ 调用 draft_outreach_message()
   → 调用 send_after_approval()  ← require_approval=True
      → 写入 agent_pending_actions（status=pending）
      → WebSocket 推送给 Agent 所有者：type=pending_action_created
   ↓
Agent 返回最终回复给所有者："已生成线索卡片，待您确认后发出"
   ↓
前端展示「待确认任务卡片」（见 4.3）
   ↓
用户点击「确认发送」或「拒绝」
   → POST /agents/{agent_id}/pending-actions/{action_id}/review
      body: { "decision": "approved" | "rejected", "note": "..." }
   ↓
后端执行（approved）或丢弃（rejected）
   → 写 agent_audit_logs（content_hash + prompt_hash）
   → 更新 agent_pending_actions.status
   → WebSocket 推送执行结果给所有者
```

### 4.3 前端「待确认任务卡片」

在 Agent 与所有者的私聊会话中，待确认任务以特殊气泡展示：

```
┌─────────────────────────────────────────────┐
│ 🤖 销售小助手 · 等待您确认                      │
│─────────────────────────────────────────────│
│ 目标：@张三（广场用户，发帖含"找供应商"关键词）     │
│ 草稿消息：                                     │
│   "您好，我们有相关产品，方便聊一下吗？"           │
│─────────────────────────────────────────────│
│ 过期时间：2026-05-09 22:00（剩余 11h 58m）      │
│                                               │
│   [ ✓ 确认发送 ]   [ ✗ 拒绝 ]   [ ✏️ 修改 ] │
└─────────────────────────────────────────────┘
```

- 「修改」：打开文本编辑框，用户改后确认（新文本依然走审计日志）
- 过期后卡片变灰，显示「已自动取消」

### 4.4 过期任务处理

```python
# backend/tasks/expire_pending_actions.py（定时任务，每 5 分钟执行一次）

async def expire_overdue_actions():
    expired = await PendingActionStore.get_expired()
    for action in expired:
        await PendingActionStore.update_status(action.id, "expired")
        # 通知 Agent 所有者
        await ws_manager.send_to_user(action.agent.owner_id, {
            "type": "pending_action_expired",
            "action_id": str(action.id),
            "agent_name": action.agent.name,
        })
```

---

## 五、WebSocket 多用户扩展性设计

### 5.1 单机方案（P0 阶段）

用 Python `dict` 维护连接映射，单进程内有效：

```python
# backend/ws/connection_manager.py

from fastapi import WebSocket
from collections import defaultdict

class ConnectionManager:
    def __init__(self):
        # user_id -> set of active WebSocket connections（同一用户多标签页）
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, user_id: str, ws: WebSocket):
        await ws.accept()
        self._connections[user_id].add(ws)

    def disconnect(self, user_id: str, ws: WebSocket):
        self._connections[user_id].discard(ws)

    async def send_to_user(self, user_id: str, data: dict):
        dead = set()
        for ws in self._connections.get(user_id, set()):
            try:
                await ws.send_json(data)
            except Exception:
                dead.add(ws)
        self._connections[user_id] -= dead
```

### 5.2 多实例方案（P2 阶段，水平扩容时启用）

引入 **Redis Pub/Sub** 作为跨进程消息总线，每个实例订阅频道，再投递给本进程内的 WS 连接：

```
用户 A 发消息 → 实例 1 的 WS 接收
   ↓ 实例 1 处理后
PUBLISH channel:user_B:msg <json>
   ↓ Redis 广播
实例 2 订阅收到 → 找到用户 B 的 WS 连接 → 发送
```

```python
# backend/ws/redis_pubsub.py（P2 阶段启用）

import asyncio, json
import aioredis

redis = aioredis.from_url("redis://localhost:6379")

async def publish(user_id: str, data: dict):
    await redis.publish(f"ws:user:{user_id}", json.dumps(data))

async def subscribe_and_relay(user_id: str, ws_manager: ConnectionManager):
    async with redis.pubsub() as pubsub:
        await pubsub.subscribe(f"ws:user:{user_id}")
        async for msg in pubsub.listen():
            if msg["type"] == "message":
                data = json.loads(msg["data"])
                await ws_manager.send_to_user(user_id, data)
```

### 5.3 断线重连与消息补偿

```
客户端断线后重连：
   ↓ 建立 WS 连接时发送 { type: "reconnect", last_message_id: "uuid" }
   ↓ 服务端查询该 conversation 在 last_message_id 之后的所有消息
   ↓ 批量推送补偿消息（type: "message_catchup"）
```

```python
# backend/api/ws_handler.py（断线重连逻辑）

@app.websocket("/ws/{user_id}")
async def websocket_endpoint(ws: WebSocket, user_id: str):
    await manager.connect(user_id, ws)
    try:
        while True:
            data = await ws.receive_json()
            if data.get("type") == "reconnect":
                # 推送离线期间错过的消息
                missed = await MessageStore.get_after(
                    user_id=user_id,
                    after_message_id=data.get("last_message_id"),
                    limit=50,
                )
                await ws.send_json({"type": "message_catchup", "messages": missed})
            else:
                await handle_message(data, user_id, ws)
    except WebSocketDisconnect:
        manager.disconnect(user_id, ws)
```

---

## 六、Agent 联系人边界情况处理

### 6.1 Agent DM 与 Agent 调用日志的存储隔离

```
conversations（type=agent_dm）
    └── messages（用户发的消息 + Agent 回复的消息，content_type=text）
            ← 面向用户的「聊天记录」视图

agent_invocation_logs
    └── 每次 Harness 调用的完整快照（工具调用、tokens、延迟）
            ← 面向 Agent 管理员的「运营日志」视图
```

两个表之间通过 `conversation_id` 关联，但独立查询，互不干扰。

### 6.2 Agent 停用后的状态处理

| 场景 | 处理方式 |
|------|---------|
| Agent 被「停用」（status=paused） | 联系人角标变为「已停用」；发消息时返回系统消息「该 Agent 已暂停服务」 |
| Agent 被「删除」（status=deleted） | 软删除：联系人隐藏（`is_hidden=true`）；历史会话归档，可查阅不可回复 |
| Agent 恢复启用 | 联系人重新出现；可继续之前的历史会话 |

```python
# backend/api/agent_dm_handler.py

async def handle_agent_dm(message: str, agent_id: str, user_id: str, ws_send):
    agent = await AgentConfigStore.get(agent_id)
    if agent.status == "deleted":
        await ws_send({"type": "system_message", "text": "该 Agent 已被删除，无法继续对话。"})
        return
    if agent.status == "paused":
        await ws_send({"type": "system_message", "text": f"「{agent.name}」当前已停用，请联系管理员。"})
        return
    # 正常调用 Harness
    await run_agent(..., agent_id=agent_id)
```

### 6.3 群聊中 @Agent 的上下文隔离

- 群聊中 @Agent → 触发 Agent 调用，但上下文 **仅包含该群最近 N 条消息**，不包含 Agent DM 中的私聊历史
- `conversation_id` 使用群聊的 `conversation_id`，不是 Agent DM 的 `conversation_id`
- Agent 配置中的 `tools_config.read_history` 权限，限制 Agent 只能读取当前 `conversation_id` 下的历史

```python
# 群聊 @ 触发时的 context 构建
history = await MessageStore.get_recent(
    conversation_id=group_conversation_id,   # ← 严格限定为当前群
    limit=10
)
```

---

## 七、关键 API 端点补全

### 7.1 Agent 管理

```
POST   /agents                          创建 Agent
GET    /agents                          列出我的 Agent
GET    /agents/{id}                     获取 Agent 详情（含 tools_config）
PUT    /agents/{id}                     更新 Agent 配置
DELETE /agents/{id}                     软删除 Agent
POST   /agents/{id}/pause               暂停/恢复 Agent

GET    /agents/{id}/invocation-logs     调用日志（分页）
GET    /agents/{id}/stats               Agent 用量统计（calls, tokens, feedback 分布）
```

### 7.2 知识库

```
POST   /kb                              创建知识库
GET    /kb                              列出我的知识库
POST   /kb/{id}/documents               上传文档（multipart/form-data）
GET    /kb/{id}/documents               文档列表（含索引状态）
DELETE /kb/{id}/documents/{doc_id}      删除文档（同步删向量库）
GET    /kb/{id}/search?q=xxx&top_k=3   手动检索调试接口
```

### 7.3 人工确认闸门

```
GET    /agents/{id}/pending-actions     待确认任务列表
POST   /agents/{id}/pending-actions/{action_id}/review
       body: { "decision": "approved|rejected", "note": "..." }
```

---

## 八、前端组件架构（五模块路由）

```
src/
├── App.tsx                  顶层路由 + 布局（侧边五 Tab）
├── routes/
│   ├── ChatRoute.tsx        聊天模块
│   ├── ContactsRoute.tsx    联系人模块（含 Agent 联系人）
│   ├── AgentRoute.tsx       Agent 中心（列表 + 详情 + 创建向导）
│   ├── MomentsRoute.tsx     朋友圈（UI 壳，P2 阶段实现）
│   └── PlazaRoute.tsx       广场（UI 壳，P3 阶段实现）
├── components/
│   ├── chat/
│   │   ├── ConversationList.tsx
│   │   ├── MessageThread.tsx
│   │   ├── MessageBubble.tsx
│   │   ├── InputArea.tsx        （文字/emoji/语音切换）
│   │   └── PendingActionCard.tsx ← 人工确认闸门卡片（重点）
│   ├── agent/
│   │   ├── AgentCard.tsx        （列表中的 Agent 卡片）
│   │   ├── AgentCreateWizard.tsx （创建向导，步骤式表单）
│   │   ├── AgentConfigEditor.tsx （配置详情编辑）
│   │   ├── KbUploader.tsx       （知识库文档上传，含状态轮询）
│   │   └── AgentInvocationLog.tsx
│   └── shared/
│       ├── RouteIndicator.tsx   （V4 保留）
│       └── EvalPanel.tsx        （V4 保留，扩展为 per-Agent 视图）
├── hooks/
│   ├── useChatSocket.ts     （V4 保留，扩展断线重连）
│   ├── useAgentConfig.ts    （Agent CRUD + 配置管理）
│   └── usePendingActions.ts （待确认任务轮询 / WS 推送）
└── stores/
    ├── chatStore.ts         （Zustand，会话 + 消息）
    └── agentStore.ts        （Zustand，Agent 列表 + 配置缓存）
```

---

## 九、与 V4 代码库的详细映射

| V4 组件 | V5.1 去向 | 改动幅度 |
|---------|----------|---------|
| `harness/agent_loop.py` | 保留，增加 `agent_id` 参数 + 动态工具组装 | 中 |
| `router/classifier.py` | 保留，平台级路由仍适用于非 Agent DM 场景 | 小 |
| `router/fast_path.py` | 保留，但 Agent DM 默认跳过 fast_path | 小 |
| `memory/session_store.py` | 扩展为 `ConversationStore`，支持 agent_dm 类型 | 中 |
| `evaluation/eval_logger.py` | 扩展为 `agent_invocation_logs`，增加 per-Agent 维度 | 中 |
| `api/ws_handler.py` | 重构，分离为 `ws/im_handler.py` + `ws/agent_dm_handler.py` | 大 |
| `memory/db.py` (SQLite) | 迁移到 PostgreSQL，表结构见第一章 | 大 |
| 前端组件 | 全部保留，扩展到五模块路由结构 | 大（新增） |

---

## 十、「杀手级 Demo」场景（面试演示重点）

### 场景：Sales Agent 完整工作流

1. **创建 Sales Agent**
   - 在 Agent 中心点击「+ 新建」→ 选择「销售 Agent 模板」
   - 填写：名称「销售小助手」、系统提示词（内置销售话术引导）
   - 绑定知识库（上传产品手册 PDF）、开启广场扫描

2. **Agent 自动发现线索**
   - 广场中某用户发帖「求推荐 SaaS 管理工具」
   - Sales Agent 触发扫描 → 生成线索卡片 → 写入 pending_actions
   - 联系人 Tab 中「销售小助手」有红点提示

3. **人工确认**
   - 进入 Agent DM → 看到「待确认任务卡片」
   - 预览草稿消息、点击「✓ 确认发送」
   - 系统自动发私信给目标用户，同时写审计日志

4. **可观测性**
   - 查看「调用日志」：完整工具链（plaza_search → build_lead_card → send_after_approval）
   - 查看「审计日志」：消息内容 hash + 操作者 + 时间戳

**这个演示路径展示了：Harness 工程、动态工具权限、知识库检索、人工闸门合规、可观测性——恰好覆盖 Agent 开发工程师岗位的全部核心能力。**

---

## 附：依赖补全（requirements.txt 新增）

```
# 知识库 Pipeline
pdfplumber==0.11.0
python-docx==1.1.0
chromadb==0.5.0         # 开发环境向量库
tiktoken==0.7.0         # 精确 token 计数（需 Python 3.11，避免 3.13 编译问题）

# PostgreSQL
asyncpg==0.29.0
sqlalchemy[asyncio]==2.0.35   # 可选，如果用 ORM

# 异步任务（P1 阶段引入）
celery==5.4.0
redis==5.0.0

# 对象存储（P1 阶段引入）
boto3==1.35.0           # S3 兼容（MinIO）
```

---

**本 Plan 文件路径**：`D:\AI\ai-im-agent\docs\plan-v5.1-technical-design.md`  
**配套文件**：与 `plan-v5-enterprise-im.md` 一起阅读，本文件是其技术细化版，战略层以 V5 为准。  
**Agent 工程范式**：Harness（Tool + Knowledge + Permission + Observability），动态工具注册 + 按需组装，不硬编码意图路由。
