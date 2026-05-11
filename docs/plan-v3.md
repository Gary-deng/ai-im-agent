# AI-IM Multi-Agent 助手项目规划（第三版 · 混合路由架构）

## 核心设计理念

v1 是流水线（不够 Agentic），v2 是纯 Agent Loop（对 IM 场景延迟过高）。
v3 的答案是：**在同一个系统里同时拥有两条路径，由路由层决定走哪条**。

```
所有请求
    ↓
[路由层 Router]
    ├── 规则引擎（关键词/语言检测，无 LLM 调用，< 5ms）
    │
    ├── Mini LLM 分类器（规则无法判断时，单次调用，< 200ms）
    │       ├── confidence > 0.85 且 is_complex=False
    │       └── confidence ≤ 0.85 或 is_complex=True
    │
    ├──[快速路径] 目标延迟 < 500ms，覆盖 ~80% 请求
    │       预置工具调用序列，跳过 Agent Loop
    │       translate / summarize / reply / escalate
    │
    └──[Agent Loop] 目标延迟 1-3s，覆盖 ~20% 复杂请求
            完整 v2 Harness 架构
            工具自由组合，Skill 按需加载，三层压缩
```

**路由层的判断依据：**
- 快速路径：单一意图、高置信度、无多步推理需求
- Agent Loop：多意图并列、引用历史上下文模糊、条件逻辑、置信度低

---

## 技术栈选型

与 v2 完全相同，新增：
- `router/` 目录（规则引擎 + Mini LLM 分类器 + 快速路径 handlers）
- `RouteIndicator.tsx`（前端显示当前路由路径和置信度）

---

## 目录结构

```
D:\AI\ai-im-agent\
├── docs/
│   ├── plan-v1.md
│   ├── plan-v2.md
│   └── plan-v3.md
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── ChatWindow.tsx
│       │   ├── MessageBubble.tsx
│       │   ├── RouteIndicator.tsx     # 【新增】显示快速/Agent路径 + 置信度
│       │   ├── AgentStatusBar.tsx     # 工具调用实时状态（Agent Loop 时显示）
│       │   └── EvalPanel.tsx          # 【扩展】加入路由分布图表
│       ├── hooks/useWebSocket.ts
│       ├── store/chatStore.ts
│       └── types/index.ts
├── backend/
│   ├── router/                        # 【核心新增】路由层
│   │   ├── __init__.py
│   │   ├── classifier.py              # 规则引擎 + Mini LLM 分类器
│   │   ├── fast_path.py               # 4 种意图的快速路径 handlers
│   │   └── complexity_detector.py     # 复杂度评分
│   ├── harness/                       # 来自 v2，完整保留
│   │   ├── agent_loop.py
│   │   ├── tool_dispatch.py
│   │   ├── context_manager.py
│   │   ├── skill_loader.py
│   │   └── background_runner.py
│   ├── tools/                         # 两条路径共享同一工具层
│   │   ├── im_tools.py
│   │   ├── memory_tools.py
│   │   ├── knowledge_tools.py
│   │   ├── translation_tools.py
│   │   ├── summary_tools.py
│   │   └── escalation_tools.py
│   ├── skills/                        # 来自 v2，完整保留（仅 Agent Loop 使用）
│   │   ├── customer_service/SKILL.md
│   │   ├── reply_suggestion/SKILL.md
│   │   ├── translation/SKILL.md
│   │   └── safety_check/SKILL.md
│   ├── memory/
│   │   ├── db.py
│   │   ├── conversation_store.py
│   │   ├── user_profile_store.py
│   │   └── vector_store.py
│   ├── evaluation/
│   │   ├── eval_logger.py             # 扩展：记录路由决策 + 各路径延迟
│   │   └── metrics.py
│   ├── api/
│   │   ├── ws_handler.py              # 更新：作为路由入口
│   │   ├── chat_router.py
│   │   └── eval_router.py
│   ├── models/
│   │   ├── message.py
│   │   └── eval.py
│   ├── config.py
│   ├── main.py
│   └── requirements.txt
├── data/
│   └── transcripts/
├── scripts/
│   ├── seed_kb.py
│   └── demo_scenario.py
├── tests/
│   ├── test_classifier.py             # 分类器准确率测试（可离线跑）
│   ├── test_fast_path.py
│   └── test_agent_loop.py
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## 路由层详细设计

### 第一级：规则引擎（无 LLM，< 5ms）

```python
# backend/router/classifier.py

import re

# 意图触发规则（关键词正则）
INTENT_RULES = {
    "translate": [
        r"翻译", r"translate", r"用(英文|中文|日文|韩文|法文|德文)",
        r"帮我.*(说|写).*(英文|中文)",
    ],
    "summarize": [
        r"总结|摘要|概括|summarize|sum up",
        r"帮我看看(聊了什么|说了啥)",
    ],
    "escalate": [
        r"投诉|退款|人工|转客服|问题(没有|无法)解决",
        r"我要(投诉|举报|找人工)",
    ],
}

# 复杂度信号（命中任意一条 → 强制走 Agent Loop）
COMPLEXITY_PATTERNS = [
    r"(翻译|摘要|总结).{0,10}(并且|然后|同时|还要).{0,10}(翻译|摘要|总结|回复|查)",
    r"(如果|假如|假设).{0,20}(那么|就|则)",
    r"(刚才|之前|上面|刚刚).{0,10}(那个|那条|那里|提到的)",
    r"(除了|另外|顺便).{0,20}(还|也|再)",
]

def rule_classify(message: str) -> dict:
    # 复杂度优先检查
    for pattern in COMPLEXITY_PATTERNS:
        if re.search(pattern, message):
            return {"route": "agent_loop", "reason": "complexity_signal", "confidence": 1.0}

    # 意图规则匹配
    for intent, patterns in INTENT_RULES.items():
        for p in patterns:
            if re.search(p, message, re.IGNORECASE):
                return {"route": "fast_path", "intent": intent, "confidence": 1.0}

    # 纯中文短消息 → 直接走 fast_path reply（无需分类器）
    if len(message) <= 30 and re.match(r'^[\u4e00-\u9fff\s，。！？、]+$', message):
        return {"route": "fast_path", "intent": "reply", "confidence": 0.9}

    # 规则无法判断 → 交给 Mini LLM 分类器
    return {"route": "llm_classify"}
```

### 第二级：Mini LLM 分类器（单次 LLM 调用，< 200ms）

```python
CLASSIFIER_SYSTEM = """You are a message router for an IM assistant.
Classify the message. Output JSON only, no explanation.

{
  "intent": "reply | translate | summarize | escalate",
  "confidence": 0.0-1.0,
  "is_complex": true | false
}

is_complex=true when:
- Multiple intents in one message
- Requires referencing ambiguous prior context
- Contains conditional logic (if...then...)
- Needs multi-step reasoning across tools
"""

async def llm_classify(message: str, recent_history: list) -> dict:
    context = format_recent(recent_history, limit=3)
    prompt = f"Recent context:\n{context}\n\nMessage: {message}"
    
    response = await llm_call_json(
        system=CLASSIFIER_SYSTEM,
        user=prompt,
        model=FAST_MODEL,   # 用最小/最快的模型，如 gpt-4o-mini
        max_tokens=64,
    )
    result = json.loads(response)
    
    if result["confidence"] > 0.85 and not result["is_complex"]:
        return {"route": "fast_path", "intent": result["intent"],
                "confidence": result["confidence"]}
    else:
        return {"route": "agent_loop",
                "reason": f"low_confidence({result['confidence']:.2f})"
                          if result["confidence"] <= 0.85
                          else f"is_complex=True"}
```

### 第三级：路由决策主函数

```python
# backend/router/classifier.py

async def route(message: str, session_id: str, user_id: str) -> dict:
    recent_history = await ConversationStore.get_recent(session_id, limit=3)
    
    # 第一级：规则引擎（< 5ms）
    result = rule_classify(message)
    
    if result["route"] == "llm_classify":
        # 第二级：Mini LLM（< 200ms）
        result = await llm_classify(message, recent_history)
    
    return result
```

---

## 快速路径 Handlers（4 种意图）

每种快速路径是**预置工具调用序列**，不经过 Agent Loop，直接顺序执行：

```python
# backend/router/fast_path.py

async def fast_reply(message, session_id, user_id, ws_send) -> dict:
    """最常见路径：普通聊天回复，目标 < 400ms"""
    # 并发拉取 profile 和最近 5 轮历史（asyncio.gather 并发）
    profile, history = await asyncio.gather(
        get_user_profile(user_id=user_id),
        get_conversation_history(session_id=session_id, limit=5),
    )
    # 单次 LLM 调用，拼入 profile + history
    reply = await llm_fast_reply(message, history, profile)
    await send_reply(text=reply, session_id=session_id)
    return {"tools": ["get_user_profile", "get_conversation_history", "send_reply"]}


async def fast_translate(message, session_id, user_id, ws_send) -> dict:
    """翻译路径，目标 < 500ms"""
    profile, lang = await asyncio.gather(
        get_user_profile(user_id=user_id),
        detect_language(text=message),
    )
    target = profile.get("language_preference", "zh")
    translated = await translate_text(text=message, target_lang=target)
    reply = f"[原文] {message}\n[译文] {translated}"
    await send_reply(text=reply, session_id=session_id)
    return {"tools": ["get_user_profile", "detect_language", "translate_text", "send_reply"]}


async def fast_summarize(message, session_id, user_id, ws_send) -> dict:
    """摘要路径，目标 < 500ms"""
    summary = await summarize_conversation(session_id=session_id, limit=30)
    await send_reply(text=f"对话摘要：\n{summary}", session_id=session_id)
    return {"tools": ["summarize_conversation", "send_reply"]}


async def fast_escalate(message, session_id, user_id, ws_send) -> dict:
    """转人工路径，目标 < 200ms（无 LLM 调用）"""
    ticket = await escalate_to_human(session_id=session_id, reason=message)
    await send_reply(
        text=f"已为您创建工单 {ticket['ticket_id']}，人工客服将在 5 分钟内联系您。",
        session_id=session_id,
    )
    return {"tools": ["escalate_to_human", "send_reply"]}


FAST_PATH_HANDLERS = {
    "reply":     fast_reply,
    "translate": fast_translate,
    "summarize": fast_summarize,
    "escalate":  fast_escalate,
}
```

**注意**：快速路径中 `fast_reply` 里那个 `llm_fast_reply` 是单次 LLM 调用（不是 Agent Loop），不需要工具 schema，只是把 history + profile 拼成 prompt 让模型直接输出回复文本。

---

## WebSocket 主处理函数（路由入口）

```python
# backend/api/ws_handler.py

async def handle_message(ws, session_id, user_id, message):
    start = time.time()

    # 通知前端：分类中
    await ws.send_json({"type": "routing", "session_id": session_id})

    # 路由决策
    route_result = await route(message, session_id, user_id)
    route_latency = (time.time() - start) * 1000

    # 通知前端：路由结果（驱动 RouteIndicator 显示）
    await ws.send_json({
        "type": "route_selected",
        "path": route_result["route"],
        "intent": route_result.get("intent"),
        "confidence": route_result.get("confidence"),
        "reason": route_result.get("reason"),
    })

    if route_result["route"] == "fast_path":
        intent = route_result["intent"]
        handler = FAST_PATH_HANDLERS[intent]
        tool_result = await handler(message, session_id, user_id, ws.send_json)
        total_latency = (time.time() - start) * 1000
        eval_logger.log_turn(session_id, message, "fast_path", intent,
                             route_result["confidence"], tool_result["tools"],
                             total_latency, route_latency)

    else:  # agent_loop
        await run_agent(session_id, user_id, message, ws.send_json, eval_logger)
        total_latency = (time.time() - start) * 1000
        eval_logger.log_turn(session_id, message, "agent_loop", None,
                             None, None, total_latency, route_latency)

    await ws.send_json({"type": "turn_done", "ms": total_latency})
```

---

## 架构数据流

```mermaid
flowchart TD
    User["用户浏览器"] -->|"WebSocket"| WS["ws_handler.py\n路由入口"]
    WS --> RuleEng["规则引擎\n< 5ms · 无LLM"]
    RuleEng -->|"命中规则"| FP["fast_path\n< 500ms"]
    RuleEng -->|"复杂度信号"| AL["agent_loop\n1-3s"]
    RuleEng -->|"规则未命中"| MiniLLM["Mini LLM 分类器\n单次调用 < 200ms"]
    MiniLLM -->|"confidence>0.85\nis_complex=false"| FP
    MiniLLM -->|"confidence≤0.85\nis_complex=true"| AL
    FP --> FPH["Fast Path Handlers\nreply/translate/summarize/escalate\n预置工具序列"]
    AL --> Loop["agent_loop.py\nwhile True"]
    Loop -->|"tool_use"| Dispatch["tool_dispatch.py"]
    Dispatch --> Tools["共享工具层\nim_tools/memory/kb/translate/summary/escalation"]
    FPH --> Tools
    Tools --> DB["SQLite + ChromaDB"]
    FPH & Loop --> EvalLog["eval_logger.py\n路由决策 + 延迟分层记录"]
    EvalLog --> EvalAPI["eval_router.py"]
    EvalAPI -->|"REST"| EvalPanel["EvalPanel.tsx\n路由分布图 + 延迟对比"]
    WS -->|"route_selected"| RouteInd["RouteIndicator.tsx\n⚡快速 / 🤖推理"]
```

---

## 前端新增：RouteIndicator

在消息发出后、回复出现前，在聊天窗口顶部显示：

```
快速路径情形：
┌────────────────────────────────┐
│  ⚡ 快速响应  翻译  0.95       │
│  规则引擎直接命中 · 预计 <500ms │
└────────────────────────────────┘

Agent Loop 情形：
┌────────────────────────────────┐
│  🤖 深度推理  多意图检测        │
│  正在调用: get_user_profile... │
└────────────────────────────────┘
```

收到 `turn_done` 后更新为实际耗时。

---

## 评测层扩展

### SQLite 新增 `turn_logs` 表

```sql
CREATE TABLE turn_logs (
    id TEXT PRIMARY KEY,
    session_id TEXT,
    user_message TEXT,
    route TEXT,                    -- 'fast_path' | 'agent_loop'
    intent TEXT,                   -- fast path 意图 or null
    complexity_reason TEXT,        -- 走 agent_loop 的原因
    classifier_confidence REAL,    -- Mini LLM 置信度
    route_latency_ms REAL,         -- 路由决策耗时（仅分类阶段）
    total_latency_ms REAL,         -- 全程耗时
    tools_called TEXT,             -- JSON 数组
    is_success INTEGER,
    error TEXT,
    created_at DATETIME
);
```

### `GET /eval/stats` 新增指标

```json
{
  "route_distribution": {
    "fast_path": 78,
    "agent_loop": 22
  },
  "latency_by_route": {
    "fast_path": {"p50": 280, "p95": 480, "p99": 620},
    "agent_loop": {"p50": 1200, "p95": 2800, "p99": 4100}
  },
  "fast_path_intent_breakdown": {
    "reply": 45, "translate": 20, "summarize": 8, "escalate": 5
  },
  "classifier_stats": {
    "rule_hit_rate": 0.65,
    "llm_classify_rate": 0.35,
    "llm_to_fast_path": 0.60,
    "llm_to_agent_loop": 0.40
  }
}
```

### EvalPanel 扩展展示

```
顶部统计卡片：
┌──────────┬──────────┬──────────┬──────────┐
│ 快速路径  │ Agent   │ P95 快速 │ P95 推理 │
│   78%    │  22%    │  480ms  │  2.8s   │
└──────────┴──────────┴──────────┴──────────┘

路由分布饼图（快速 vs Agent Loop）
延迟分布直方图（两条路径叠加）
分类器命中表（规则 vs Mini LLM vs 走向）
```

---

## WebSocket 消息协议（完整版）

```json
// 前端 → 后端
{ "type": "user_message", "session_id": "xxx", "user_id": "u1", "text": "帮我翻译这段话" }

// 后端 → 前端（路由阶段）
{ "type": "routing", "session_id": "xxx" }
{ "type": "route_selected", "path": "fast_path", "intent": "translate", "confidence": 1.0 }

// 快速路径（工具执行，无 agent 思考循环）
{ "type": "tool_call_start", "tool": "detect_language" }
{ "type": "tool_call_done",  "tool": "detect_language", "ms": 8 }
{ "type": "tool_call_start", "tool": "translate_text" }
{ "type": "tool_call_done",  "tool": "translate_text", "ms": 320 }
{ "type": "agent_reply", "text": "[原文]...\n[译文]...", "session_id": "xxx" }
{ "type": "turn_done", "ms": 380, "route": "fast_path" }

// Agent Loop 路径
{ "type": "route_selected", "path": "agent_loop", "reason": "multi_intent" }
{ "type": "tool_call_start", "tool": "get_user_profile" }
{ "type": "tool_call_done",  "tool": "get_user_profile", "ms": 12 }
{ "type": "tool_call_start", "tool": "load_skill", "skill": "translation" }
...
{ "type": "agent_reply", "text": "...", "session_id": "xxx" }
{ "type": "turn_done", "ms": 1840, "route": "agent_loop" }
```

---

## requirements.txt

与 v2 完全相同，不增加依赖：

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
openai==1.50.0
chromadb==0.5.15
pydantic==2.9.0
pydantic-settings==2.5.0
python-dotenv==1.0.1
httpx==0.27.0
aiosqlite==0.20.0
tiktoken==0.7.0
```

---

## 开发阶段（10 个 Phase）

### Phase 1：环境 + 项目骨架

```powershell
mkdir D:\AI\ai-im-agent
cd D:\AI\ai-im-agent

python -m venv .venv
.venv\Scripts\Activate.ps1

npm create vite@latest frontend -- --template react-ts
cd frontend && npm install && npm install tailwindcss @tailwindcss/vite zustand
cd ..

mkdir backend backend\router backend\harness backend\tools backend\skills
mkdir backend\skills\customer_service backend\skills\reply_suggestion
mkdir backend\skills\translation backend\skills\safety_check
mkdir backend\memory backend\evaluation backend\api backend\models
mkdir data data\transcripts scripts tests
```

`.env.example`：
```
OPENAI_API_KEY=sk-xxxxxxxx
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
FAST_MODEL=gpt-4o-mini
APP_HOST=0.0.0.0
APP_PORT=8000
FAST_PATH_CONFIDENCE_THRESHOLD=0.85
CONTEXT_COMPACT_THRESHOLD=50000
TOOL_TIMEOUT_SECONDS=5.0
```

---

### Phase 2：FastAPI + WebSocket 基础通信

- `backend/config.py`、`backend/models/message.py`
- `backend/api/ws_handler.py`：骨架，先 echo 消息，路由逻辑后填
- `backend/main.py`

**验收**：WebSocket 连接稳定，前端发消息后端 echo 回来。

---

### Phase 3：React 聊天界面

- `ChatWindow.tsx`、`MessageBubble.tsx`、`AgentStatusBar.tsx`、`EvalPanel.tsx`
- **新增** `RouteIndicator.tsx`：监听 `route_selected` 事件，显示路由徽章 + 置信度
- `useWebSocket.ts`、`chatStore.ts`

`chatStore.ts` 新增 `currentRoute` 状态：
```typescript
interface ChatState {
  messages: Message[];
  currentRoute: 'fast_path' | 'agent_loop' | null;
  routeIntent: string | null;
  routeConfidence: number | null;
  agentStatus: string | null;
  evalLogs: TurnLog[];
}
```

---

### Phase 4：规则引擎 + Mini LLM 分类器

- `backend/router/classifier.py`：`rule_classify()` + `llm_classify()` + `route()`
- `backend/router/complexity_detector.py`：复杂度正则模式库（可独立扩展）
- `backend/api/ws_handler.py`：接入 `route()` 函数，按结果分发

**验收**：
- 发送"帮我翻译这段话" → `route_selected.path = fast_path`（规则命中）
- 发送"除了翻译，再帮我总结一下" → `route_selected.path = agent_loop`（复杂度信号）

---

### Phase 5：快速路径 Handlers

- `backend/router/fast_path.py`：实现 4 个 handler（reply/translate/summarize/escalate）
- 所有 handler 直接调用 `backend/tools/` 里的函数（工具层先做 mock 实现）
- `ws_handler.py` 接入 `FAST_PATH_HANDLERS`

**验收**：翻译意图走快速路径，从消息发出到 `agent_reply` 收到，全程 < 800ms（含 mock 延迟）。

---

### Phase 6：Harness 核心（Agent Loop，来自 v2）

- `backend/harness/agent_loop.py`：while True 主循环
- `backend/harness/tool_dispatch.py`：TOOL_HANDLERS dispatch map
- `backend/harness/context_manager.py`：三层压缩
- `backend/harness/skill_loader.py`：扫描 skills/ 目录
- `ws_handler.py` 接入 `run_agent()`

**验收**：多意图消息走 Agent Loop，能完整跑通 LLM → tool_use → tool_result → LLM → send_reply 循环。

---

### Phase 7：记忆层 + 完整工具层

- SQLite 建表（5 张表 + `turn_logs`）
- `ConversationStore`、`UserProfileStore`、`VectorStore`（ChromaDB）
- 所有工具 mock → 真实实现
- `data/transcripts/` 目录

---

### Phase 8：Skill 文件 + Background Runner

- 写入 4 个 `skills/*/SKILL.md`
- `backend/harness/background_runner.py`

---

### Phase 9：评测系统扩展

- `eval_logger.py`：支持 `log_turn()` 记录 route / intent / confidence / latency
- `eval_router.py`：`GET /eval/stats` 返回路由分布 + 延迟分层数据
- `EvalPanel.tsx`：路由分布饼图 + 延迟对比 + 分类器命中统计

---

### Phase 10：测试 + Demo + README

- `tests/test_classifier.py`：用固定消息列表测试分类器准确率，**无需调 LLM API**（规则部分可纯离线测）
- `scripts/seed_kb.py`：初始化 ChromaDB
- `scripts/demo_scenario.py`：发送 6 条预设消息，覆盖：规则命中快速路径（翻译/摘要/转人工）、LLM 分类快速路径（普通回复）、Agent Loop（多意图）、Agent Loop（低置信度）
- `README.md`

---

## 本地启动

```powershell
cd D:\AI\ai-im-agent
.venv\Scripts\Activate.ps1
cd backend && uvicorn main:app --reload --port 8000

# 新终端
cd D:\AI\ai-im-agent\frontend && npm run dev
# 访问 http://localhost:5173
```

---

## 失败降级策略（完整版）

| 场景 | 触发 | 处理 |
|------|------|------|
| 规则引擎误分类 | 快速路径结果明显不对 | 用户可点"重试"，该轮记录 `retry=True`，走 Agent Loop |
| Mini LLM 调用超时 | 分类器 > 1s | 默认走 Agent Loop，记录 `route_fallback` |
| 快速路径工具失败 | 单工具抛异常 | 降级走 Agent Loop 重试，在 turn_log 记录 `fast_path_failed` |
| Agent Loop 超 20 轮 | 循环上限 | 返回固定兜底语 + 写错误日志 |
| 工具超时 | 单工具 > 5s | safe_dispatch 捕获，主循环继续 |
| LLM API 5xx/429 | 任意路径 | 指数退避重试 1 次，失败返回兜底 |

---

## 面试讲解重点（v3 版）

1. **为什么做混合架构**：纯流水线（v1）不够 Agentic，纯 Agent Loop（v2）对 IM 场景延迟过高；混合架构让系统在速度和智能之间按需切换
2. **路由层三级设计**：规则引擎（< 5ms，无成本）→ Mini LLM（< 200ms，最小成本）→ Agent Loop（1-3s，最高质量）；只有规则无法判断时才花 LLM 成本
3. **复杂度检测**：不是检测"意图是什么"，而是检测"这个请求的复杂度等级"，这是路由决策的核心
4. **工具层共享**：快速路径和 Agent Loop 调用的是同一套工具函数，不需要维护两套代码
5. **可观测性升级**：`turn_logs` 记录路由决策，可以回答"有多少请求走了快速路径"、"分类器的准确率是多少"、"快速路径比 Agent Loop 快多少"
6. **测试友好性**：规则引擎部分可以完全离线测试（无需 LLM 调用），这是 v2 纯 Agent Loop 无法做到的
7. **生产演进路径**：从 v3 出发，可以逐步用日志数据训练专属小分类器替代 Mini LLM 调用，进一步降低路由成本
