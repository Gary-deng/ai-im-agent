# AI-IM Multi-Agent 助手项目规划（第一版 · LangGraph 方案）

## 项目定位

模拟一个 IM 平台的 AI 后端能力层：用户发消息 → Agent 识别意图 → 分发给对应子 Agent（回复/摘要/翻译/转人工）→ 工具调用 → 返回结果 + 写入评测日志。面试重点在于**工程化细节**，而非模型调优。

---

## 技术栈选型

**后端**
- Python 3.11 + FastAPI（async，WebSocket 原生支持，自动生成 API 文档）
- LangGraph（Multi-Agent 状态机编排）
- LLM：OpenAI API（`base_url` 可改为 DeepSeek，接口兼容）
- SQLite（对话历史、用户画像、评测日志，零部署成本）
- ChromaDB（本地向量库，语义检索历史消息和知识库）

**前端**
- React 18 + TypeScript + Vite
- TailwindCSS
- Zustand
- 原生 WebSocket

**工具与基础设施**
- `python-dotenv`
- Docker Compose（可选）

---

## 目录结构

```
D:\AI\ai-im-agent\
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── ChatWindow.tsx
│       │   ├── MessageBubble.tsx
│       │   ├── AgentStatusBar.tsx
│       │   └── EvalPanel.tsx
│       ├── hooks/useWebSocket.ts
│       ├── store/chatStore.ts
│       ├── types/index.ts
│       └── App.tsx
├── backend/
│   ├── agents/
│   │   ├── state.py              # AgentState（LangGraph 全局状态定义）
│   │   ├── orchestrator.py       # LangGraph 图定义 + 节点连线
│   │   └── nodes/
│   │       ├── intent_node.py    # 意图分类（路由决策）
│   │       ├── reply_node.py     # 智能回复建议
│   │       ├── summary_node.py   # 长对话压缩摘要
│   │       ├── translation_node.py
│   │       └── escalation_node.py
│   ├── tools/
│   │   ├── memory_tool.py
│   │   ├── kb_search_tool.py
│   │   ├── translate_tool.py
│   │   └── escalation_tool.py
│   ├── memory/
│   │   ├── db.py
│   │   ├── conversation_store.py
│   │   ├── user_profile_store.py
│   │   └── vector_store.py
│   ├── evaluation/
│   │   ├── eval_logger.py
│   │   └── metrics.py
│   ├── api/
│   │   ├── ws_handler.py
│   │   ├── chat_router.py
│   │   └── eval_router.py
│   ├── models/
│   │   ├── message.py
│   │   └── eval.py
│   ├── config.py
│   ├── main.py
│   └── requirements.txt
├── data/
├── scripts/
│   ├── seed_kb.py
│   └── demo_scenario.py
├── tests/
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## 核心架构数据流

```
User → WebSocket → ws_handler.py
     → Agent Orchestrator (LangGraph Graph)
     → Intent Node（意图分类）
       → [reply]    → Reply Node    → Tools → SQLite/ChromaDB
       → [summary]  → Summary Node  → Tools
       → [translate]→ Translate Node→ Tools
       → [escalate] → Escalate Node → Tools
     → eval_logger.py（写入 SQLite）
     → eval_router.py（/eval 接口）
     → EvalPanel.tsx（前端评测面板）
```

---

## AgentState 核心设计

```python
# backend/agents/state.py
from typing import TypedDict, List, Optional

class AgentState(TypedDict):
    session_id: str
    user_id: str
    user_message: str
    conversation_history: List[dict]
    user_profile: dict
    intent: Optional[str]
    agent_response: Optional[str]
    tool_calls: List[dict]
    error: Optional[str]
    latency_ms: Optional[float]
    is_escalated: bool
    context_compressed: bool
```

---

## LangGraph 图结构

```
START → intent_node → [条件路由]
    → reply_node → END
    → summary_node → reply_node → END
    → translation_node → reply_node → END
    → escalation_node → END
```

意图分类规则：
- 消息包含"总结/摘要/概括" → summary
- 检测到非中文/英文混合 → translate
- 包含"投诉/退款/人工/问题解决不了" → escalate
- 其余 → reply

---

## requirements.txt

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
langgraph==0.2.28
langchain==0.3.0
langchain-openai==0.2.0
langchain-community==0.3.0
chromadb==0.5.15
pydantic==2.9.0
python-dotenv==1.0.1
httpx==0.27.0
aiosqlite==0.20.0
tiktoken==0.7.0
```

---

## 开发阶段（8 个 Phase）

1. **Phase 1**：环境搭建 + 项目骨架
2. **Phase 2**：FastAPI + WebSocket 基础通信
3. **Phase 3**：React 聊天界面
4. **Phase 4**：LangGraph Agent 核心编排（5 节点 + 意图路由）
5. **Phase 5**：记忆层（SQLite + ChromaDB + 长对话压缩）
6. **Phase 6**：工具层（5 个工具 + safe_tool_call 超时封装）
7. **Phase 7**：评测系统（eval_logger + eval_router + EvalPanel）
8. **Phase 8**：失败处理 + seed_kb + demo_scenario + README

---

## 面试讲解重点

1. Agent 状态机设计：LangGraph 节点 + 条件路由
2. 长对话压缩：阈值触发 → 摘要 → context = 摘要 + 最近 5 轮
3. 工具失败兜底：safe_tool_call 统一超时封装
4. 延迟控制：意图分类和工具调用并发（asyncio.gather），目标 < 2s P95
5. 与 IM 后端解耦：Agent 只消费消息文本，通过 WebSocket 接入
6. 评测体系：每轮记录意图、工具、延迟、错误
