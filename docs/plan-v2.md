# AI-IM Multi-Agent 助手项目规划（第二版 · Harness 工程）

## 核心思想转变

第一版用 LangGraph 搭了一个 `intent_node → 条件路由 → reply_node` 的状态机。这是**硬编码分支替模型做决策**，把 LLM 楔进过程式流水线里当"美化了的文本补全节点"。

**正确的理解：**
- Agency（感知/推理/行动的能力）来自模型训练，不是来自外部代码
- 我们的工作是构建 **Harness = 工具 + 知识 + 观察 + 行动接口 + 权限边界**
- 模型是驾驶者，Harness 是载具。造好载具，模型会完成剩下的

```
旧版（提示词水管工）:
User → Intent Node → 条件路由 → Reply/Summary/Translate Node → 工具

新版（Harness 工程）:
User → Agent Loop → LLM（模型自己决定调什么工具）→ Tool Dispatch → 执行
```

---

## 技术栈选型

**后端**
- Python 3.11 + FastAPI
- LLM：OpenAI-compatible API（openai SDK，base_url 可切 DeepSeek）
- SQLite + ChromaDB
- **去掉 LangGraph / LangChain**，改用自建 Harness 核心

**前端**（与第一版相同）
- React 18 + TypeScript + Vite + TailwindCSS + Zustand

---

## 目录结构

```
D:\AI\ai-im-agent\
├── docs/
│   ├── plan-v1.md
│   └── plan-v2.md
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── ChatWindow.tsx
│       │   ├── MessageBubble.tsx
│       │   ├── AgentStatusBar.tsx    # 监听 tool_call_start/done 事件
│       │   └── EvalPanel.tsx
│       ├── hooks/useWebSocket.ts
│       ├── store/chatStore.ts
│       └── types/index.ts
├── backend/
│   ├── harness/                      # 【核心】Harness 机制层
│   │   ├── agent_loop.py             # 主循环：while True + stop_reason
│   │   ├── tool_dispatch.py          # TOOL_HANDLERS dispatch map
│   │   ├── context_manager.py        # 三层压缩：micro/auto/manual compact
│   │   ├── skill_loader.py           # SkillLoader
│   │   └── background_runner.py      # 守护线程 + 通知队列
│   ├── tools/
│   │   ├── im_tools.py               # get_conversation_history, send_reply
│   │   ├── memory_tools.py           # get/update user_profile
│   │   ├── knowledge_tools.py        # search_knowledge_base
│   │   ├── translation_tools.py      # translate_text, detect_language
│   │   ├── summary_tools.py          # summarize_conversation（子Agent）
│   │   └── escalation_tools.py       # escalate_to_human
│   ├── skills/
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
│   │   ├── eval_logger.py            # 包裹 tool_dispatch，记录每次工具调用
│   │   └── metrics.py
│   ├── api/
│   │   ├── ws_handler.py
│   │   ├── chat_router.py
│   │   └── eval_router.py
│   ├── models/
│   ├── config.py
│   ├── main.py
│   └── requirements.txt
├── data/
│   └── transcripts/                  # auto_compact 保存完整历史
├── scripts/
│   ├── seed_kb.py
│   └── demo_scenario.py
├── tests/
├── .env.example
└── README.md
```

---

## Harness 核心：Agent Loop

```python
async def run_agent(session_id, user_id, message, ws_send, eval_logger):
    messages = build_initial_context(session_id, user_id, message)

    for _ in range(20):                          # 安全上限
        micro_compact(messages)                  # Layer 1
        if estimate_tokens(messages) > 50_000:
            messages[:] = await auto_compact(messages, session_id)  # Layer 2

        notifs = BG.drain_notifications()
        if notifs:
            messages.append({"role": "user", "content": f"<bg>{notifs}</bg>"})

        response = await llm_call(messages, TOOL_SCHEMAS)
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            break

        results = []
        for block in response.content:
            if block.type == "tool_use":
                output = await safe_dispatch(block.name, block.input,
                                             session_id, ws_send, eval_logger)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": str(output)[:50_000],
                })
        messages.append({"role": "user", "content": results})
```

**关键洞察：**
- 不存在 intent_node，模型从 context 自己判断下一步调什么工具
- `send_reply` 本身也是工具，模型调用时 Harness 推 WebSocket 消息给前端
- 循环不变，所有能力通过工具注册扩展

---

## Tool Dispatch Map（11 个工具）

```python
TOOL_HANDLERS = {
    "get_conversation_history": ...,
    "get_user_profile":         ...,
    "update_user_profile":      ...,
    "search_knowledge_base":    ...,
    "translate_text":           ...,
    "detect_language":          ...,
    "summarize_conversation":   ...,   # 子 Agent，独立 messages[]
    "escalate_to_human":        ...,
    "send_reply":               ...,   # 推 WebSocket
    "load_skill":               ...,   # 按需加载 SKILL.md
    "compact":                  ...,   # 手动压缩
}
# 加工具 = 加 handler + 加 schema。循环永远不变。
```

---

## Skill Loading（两层注入）

- **Layer 1**（System Prompt，低成本）：只列 Skill 名称和描述，约 100 tokens/个
- **Layer 2**（tool_result，按需）：模型调用 `load_skill("customer_service")` 时才加载完整内容

4 个 Skill：`customer_service` / `reply_suggestion` / `translation` / `safety_check`

---

## 三层 Context Compression

```
Layer 1 — micro_compact（每轮静默）:
  将 3 轮以前的 tool_result 替换为 "[Previous: used {tool_name}]"

Layer 2 — auto_compact（token > 50k 时）:
  1. 完整 messages[] 写入 data/transcripts/{session_id}_{ts}.jsonl
  2. 子 Agent（独立 context）生成摘要
  3. 摘要存 SQLite sessions.summary
  4. 主 messages[] 替换为 [Compressed] + 摘要

Layer 3 — manual compact（模型主动调用）:
  与 auto_compact 流程相同
```

完整历史通过 transcript 文件保存磁盘，信息没有真正丢失。

---

## requirements.txt（去掉 LangGraph）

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

## 开发阶段（8 个 Phase）

1. **Phase 1**：环境 + 项目骨架 + 保存规划文件
2. **Phase 2**：FastAPI + WebSocket 基础通信
3. **Phase 3**：React 聊天界面（AgentStatusBar 监听 tool_call 事件）
4. **Phase 4**：Harness 核心（agent_loop + tool_dispatch + context_manager + skill_loader）
5. **Phase 5**：记忆层（SQLite 五张表 + ChromaDB + transcripts 目录）
6. **Phase 6**：工具层（11 个工具 + safe_dispatch 超时中间件）
7. **Phase 7**：4 个 SKILL.md + background_runner
8. **Phase 8**：评测系统 + 降级处理 + seed_kb + demo_scenario + README

---

## 面试讲解重点

1. **为什么不用 LangGraph**：预置路由是硬编码分支替模型决策，是"提示词水管工"
2. **Harness 三要素**：工具（dispatch map）+ 知识（skill loading）+ 上下文管理（三层压缩）
3. **Skill Loading 两层设计**：描述便宜，内容按需，不浪费 token
4. **子 Agent 做摘要**：独立 messages[]，不污染主对话
5. **三层压缩**：micro 每轮静默 → auto 阈值触发 → manual 模型主动，历史永久在磁盘
6. **评测在 Harness 层**：safe_dispatch 包裹每次工具调用，不侵入业务逻辑
7. **延迟控制**：5s 工具超时、20 轮上限、background_runner 不阻塞主对话
