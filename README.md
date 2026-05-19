# AI-IM Agent

> 企业级 IM + 多 Agent 演示平台 · v5.3.0

一个将即时通讯（IM）与可配置 AI Agent 深度融合的全栈原型系统。Agent 以"好友/群成员"的形式自然融入聊天，支持知识库检索、工具调用、人工审批等生产级能力。

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green)
![React](https://img.shields.io/badge/React-18-61dafb)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178c6)
![License](https://img.shields.io/badge/License-MIT-yellow)

<p align="center">
  <img src="docs/screenshots/02-chat.png" alt="聊天主界面" width="720" />
  <br /><em>聊天主界面：私聊 / 群聊 / Agent 对话与审批流</em>
</p>

---

## 目录

- [界面预览](#界面预览)
- [Agent 场景演示](#agent-场景演示)
- [功能概览](#功能概览)
- [技术架构](#技术架构)
- [快速开始](#快速开始)
- [项目结构](#项目结构)
- [配置说明](#配置说明)
- [核心机制](#核心机制)
- [API 文档](#api-文档)
- [常见问题](#常见问题)

---

## 界面预览

> 以下截图来自本地开发环境（`npm run dev` + `uvicorn`），已填充演示数据。你可运行 `python scripts/capture_readme_screenshots.py` 自行重新生成。

### 登录与 IM 主流程

| 登录 / 注册 | 聊天 | 通讯录 |
|:---:|:---:|:---:|
| ![登录](docs/screenshots/01-login.png) | ![聊天](docs/screenshots/02-chat.png) | ![通讯录](docs/screenshots/03-contacts.png) |

| 朋友圈 | 广场 | 智能总结 |
|:---:|:---:|:---:|
| ![朋友圈](docs/screenshots/04-moments.png) | ![广场](docs/screenshots/05-plaza.png) | ![智能总结](docs/screenshots/06-smart-summary.png) |

**怎么用：**

1. **登录页**：邮箱注册 / 登录，风格与主应用一致。
2. **聊天**：左侧会话列表，右侧消息流；与 Agent 私聊、群聊、@Agent 均可；高风险操作会弹出「待审批」卡片。
3. **通讯录**：查看用户与 Agent 好友，快速发起私聊。
4. **朋友圈 / 广场**：UGC 内容与运营、销售 Agent 的发布 / 线索扫描场景。
5. **智能总结**：选择群会话，一键生成结构化纪要（结论 / 待办 / 风险）。

### Agent 工作台

| Agent 列表 | 新建 Agent（模板向导） |
|:---:|:---:|
| ![Agent 列表](docs/screenshots/07-agent-list.png) | ![新建 Agent](docs/screenshots/08-agent-create.png) |

| 总结 Agent · 配置 | 销售 Agent · 配置 | 运营 Agent · 配置 |
|:---:|:---:|:---:|
| ![总结 Agent](docs/screenshots/09-agent-summary-config.png) | ![销售 Agent](docs/screenshots/10-agent-sales-config.png) | ![运营 Agent](docs/screenshots/11-agent-operations-config.png) |

| 销售 Agent · 试用对话 | 知识库管理 |
|:---:|:---:|
| ![试用对话](docs/screenshots/12-agent-sales-playground.png) | ![知识库](docs/screenshots/13-agent-kb.png) |

**Agent 详情页五个 Tab：**

| Tab | 作用 |
|-----|------|
| ⚙️ 配置 | 系统提示词、模型、温度、工具权限（中文友好名称） |
| 📚 知识库 | 上传 PDF / DOCX / TXT，供 RAG 检索 |
| 📋 日志 | 调用记录与路由路径 |
| 📊 分析 | 调用量、延迟、反馈统计 |
| 🧪 试用对话 | 流式试跑，无需离开配置页 |

---

## Agent 场景演示

内置四类业务模板，创建时即可看到完整默认提示词与工具权限，开箱即用。

### 总结 Agent

![总结 Agent 配置](docs/screenshots/09-agent-summary-config.png)

| 能力 | 说明 |
|------|------|
| 典型入口 | 聊天页群聊 →「智能总结」；或与总结 Agent 私聊 |
| 核心工具 | 对话总结、用户画像 |
| 演示话术 | 「帮我总结产品研发群最近 50 条消息的重点和待办」 |
| 输出形态 | 结论 / 待办 / 风险 / 未决问题，结构化 Markdown |

### 销售 Agent

![销售 Agent 配置](docs/screenshots/10-agent-sales-config.png)

| 能力 | 说明 |
|------|------|
| 线索发现 | `scan_social_for_leads` 扫描广场帖、朋友圈，按意向关键词打分 |
| 互动跟进 | `engage_lead` 在帖子下评论（需人工审批） |
| 私域沉淀 | `send_lead_dm` 发起私聊并创建会话（需人工审批） |
| 漏斗管理 | `list_my_leads` / `update_lead_status` 跟踪 new → contacted → engaged → converted |

**推荐体验路径：**

```
1. 对销售 Agent 说：「扫描广场和朋友圈，找最近有采购意向的线索」
2. 查看线索列表，选高分线索
3. 生成评论文案 → 在 UI 中批准 → 广场/朋友圈出现互动
4. 生成私聊邀请 → 批准 → 通讯录出现新私聊会话
```

![销售 Agent 试用对话](docs/screenshots/12-agent-sales-playground.png)

### 运营 Agent

![运营 Agent 配置](docs/screenshots/11-agent-operations-config.png)

| 能力 | 说明 |
|------|------|
| 内容生成 | 活动方案、朋友圈文案、广场帖子 |
| 发布渠道 | `post_to_moments` / `post_to_plaza`（均需人工审批） |
| 演示话术 | 「根据我们新品发布写一条朋友圈，语气专业但亲切」 |
| 审批后效果 | 内容出现在「朋友圈」或「广场」Feed |

### 自定义 Agent

通过「新建 Agent → 自定义」或 Builder 对话创建；配置界面与模板 Agent 相同，工具与提示词完全可调。

---

## 功能概览

| 模块 | 功能 |
|------|------|
| 💬 **即时通讯** | 私聊、群聊、未读提醒、消息历史 |
| 🤖 **多 Agent** | 模板创建、系统提示词、工具权限、每日配额 |
| 🧠 **混合路由** | 低延迟快速路径 vs 完整 Agent 循环，自动分流 |
| 📚 **知识库 RAG** | 上传 PDF/DOCX/TXT，Embedding 检索增强回答 |
| 🔧 **工具调用** | 翻译、摘要、联网搜索、群发、朋友圈发布等 |
| ✅ **人工审批** | 高风险操作（发帖/发圈）进入 pending 流程，人工确认后执行 |
| 📸 **朋友圈 / 广场** | UGC 发布、运营 Agent 文案链路、销售线索扫描 |
| 🎤 **语音输入** | 录音上传 + Whisper 转写 |
| 📊 **评测面板** | 路由分布、延迟统计（P50/P95/P99）、用户反馈 |

---

## 技术架构

```
┌──────────────────────────────────────────────────────────┐
│                     前端 React 18                         │
│  Zustand 状态 │ react-router │ WebSocket Hook │ Vite 5   │
└──────────────────────┬───────────────────────────────────┘
                       │ HTTP REST + WebSocket
┌──────────────────────▼───────────────────────────────────┐
│                    后端 FastAPI                            │
│                                                          │
│  ┌─────────────┐   ┌──────────────────────────────────┐  │
│  │  WS Handler │──▶│  混合路由                         │  │
│  │  /ws        │   │  Classifier → fast_path          │  │
│  └─────────────┘   │           → agent_loop           │  │
│                    └──────────────┬───────────────────┘  │
│                                   │                      │
│  ┌────────────────────────────────▼───────────────────┐  │
│  │  Agent Loop                                        │  │
│  │  tool_assembler → LLM function calling → tools    │  │
│  │  require_approval → PendingStore → 人工审批         │  │
│  └────────────────────────────────────────────────────┘  │
│                                                          │
│  ┌──────────────┐  ┌─────────────┐  ┌────────────────┐  │
│  │  知识库管道   │  │  SQLite DB  │  │  EvalLogger    │  │
│  │  解析→分块   │  │  aiosqlite  │  │  turn_logs     │  │
│  │  →Embedding  │  │             │  │  invoc_logs    │  │
│  └──────────────┘  └─────────────┘  └────────────────┘  │
└──────────────────────────────────────────────────────────┘
                       │
              ┌────────▼────────┐
              │  OpenAI API      │
              │  (或兼容中转)     │
              └─────────────────┘
```

### 混合路由设计

```
用户消息
  │
  ├─ 复杂度检测（正则）
  ├─ 关键词规则匹配
  └─ LLM 意图分类
         │
         ├─ fast_path（置信度 > 0.85）── 并行拉 profile/KB，流式回复
         └─ agent_loop ─────────────── 多轮 function calling（最多4轮）
```

---

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+

### 1. 克隆项目

```bash
git clone https://github.com/Gary-deng/ai-im-agent.git
cd ai-im-agent
```

### 2. 后端配置

```bash
# 安装依赖（已包含所有必要包及版本约束）
pip install -r backend/requirements.txt

# 复制并填写环境变量
cp backend/.env.example backend/.env
```

编辑 `backend/.env`，至少填写 API Key：

```env
# OpenAI 官方
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxx
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=deepseek-v4-flash

# 或国内中转（智谱、硅基流动、DeepSeek 等兼容 OpenAI 接口均可）
# OPENAI_API_KEY=你的key
# OPENAI_BASE_URL=https://api.deepseek.com
# OPENAI_MODEL=deepseek-v4-flash
```

> **注意**：不填 `OPENAI_API_KEY` 时系统自动切换 Mock 模式，前端会显示黄色提示条，Agent 回复为模拟内容，其余功能正常可用。

### 3. 启动后端

```bash
# 在项目根目录执行
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

启动成功后访问：
- API 服务：http://localhost:8000
- 接口文档：http://localhost:8000/docs

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端默认运行在：http://localhost:5173

### 5. 初始化演示数据（可选）

注册账号登录后，在 **Agent** 页面点击 **「演示数据 Seed」**，可一键生成：

- 4 个演示群 + 4 路私聊（合计 **340+** 条消息）
- 10 条朋友圈、12 条广场帖子
- 演示用户 `alice@demo.com` 等（密码 `demo1234`）

也可调用 API：`POST /demo/seed`（需 JWT）。

### 6. 重新生成 README 截图（可选）

前后端启动后执行：

```bash
python scripts/capture_readme_screenshots.py
```

脚本会自动注册演示账号、填充数据、创建三类模板 Agent，并将 PNG 输出到 `docs/screenshots/`。

---

## 项目结构

```
ai-im-agent/
├── backend/
│   ├── main.py              # FastAPI 入口，路由注册
│   ├── config.py            # pydantic-settings 配置
│   ├── llm_client.py        # OpenAI 客户端工厂
│   ├── requirements.txt     # Python 依赖（含版本锁定）
│   ├── .env.example         # 环境变量模板
│   ├── api/                 # HTTP + WebSocket 路由
│   │   ├── ws_handler.py    # WebSocket 消息中枢
│   │   ├── auth_router.py   # 注册/登录/JWT
│   │   ├── agent_router.py  # Agent CRUD + Playground
│   │   ├── conversation_router.py
│   │   ├── kb_router.py     # 知识库上传与查询
│   │   ├── pending_router.py# 人工审批流
│   │   └── ...              # 群组、朋友圈、广场、评测等
│   ├── harness/             # Agent 执行引擎
│   │   ├── agent_loop.py    # 多轮 function calling 主循环
│   │   ├── tool_registry.py # 工具注册表（权限/审批声明）
│   │   ├── tool_assembler.py# 按 Agent 配置动态组装工具
│   │   └── skill_loader.py  # SKILL.md 技能发现
│   ├── router/              # 混合路由决策
│   │   ├── classifier.py    # 意图分类（规则 + LLM）
│   │   ├── fast_path.py     # 低延迟快速路径
│   │   └── complexity_detector.py
│   ├── kb/                  # 知识库 RAG 管道
│   │   ├── pipeline.py      # 文档处理流水线
│   │   ├── embedder.py      # Embedding（真实/Mock）
│   │   └── retriever.py     # 余弦相似度检索
│   ├── memory/              # 数据持久化
│   │   ├── db.py            # SQLite 建表 + 迁移
│   │   └── *_store.py       # 各实体 CRUD
│   ├── tools/               # 工具实现
│   └── skills/              # SKILL.md 技能描述文件
│       ├── customer_service/
│       ├── reply_suggestion/
│       ├── safety_check/
│       └── translation/
├── frontend/
│   ├── src/
│   │   ├── App.tsx          # 路由布局 + LLM 状态条
│   │   ├── stores/          # Zustand 状态（auth/chat/agent）
│   │   ├── hooks/
│   │   │   └── useChatSocket.ts  # WebSocket 封装 + Thinking 动画
│   │   ├── routes/          # 页面级组件
│   │   │   ├── ChatRoute.tsx
│   │   │   ├── AgentRoute.tsx
│   │   │   ├── ContactsRoute.tsx
│   │   │   ├── MomentsRoute.tsx
│   │   │   └── PlazaRoute.tsx
│   │   └── components/      # 可复用 UI 组件
│   └── vite.config.ts
├── docs/                    # 历版规划文档（v1~v5.2）
├── tests/                   # 后端单元测试
└── scripts/                 # 工具脚本（seed_kb 等）
```

---

## 安全与隐私（Fork / 部署前必读）

本仓库**不包含任何真实密钥**：`backend/.env.example` 中的值均为占位符；运行所需的真实凭据请放入本地 `backend/.env`，该文件已被 `.gitignore` 忽略，不会进入 git 历史。

**第一次克隆/fork 后，请按下列清单逐项确认**：

| # | 项目 | 操作 |
|---|---|---|
| 1 | OpenAI 密钥 | 在 `backend/.env` 设置 `OPENAI_API_KEY`；**绝不要**写回 `.env.example` |
| 2 | JWT 密钥 | 生成强随机值并写入 `JWT_SECRET`，建议 `python -c "import secrets;print(secrets.token_hex(32))"` |
| 3 | CORS 白名单 | 生产部署时把 `ALLOWED_ORIGINS` 收窄到你自己的域名，删除 `localhost` 条目 |
| 4 | 默认演示账号 | 仅用于 demo；上线前请删除 `tools/seed_demo.py` 创建的测试用户 |
| 5 | 上传目录 | `data/uploads/` 中的文件可能含用户敏感内容，不要在公网开放该目录的索引/列表 |
| 6 | SQLite 数据库 | `data/app.db` 已被 `.gitignore`，但若你做了备份请单独保护，里面有密码哈希 |

**已防呆的事项**：

- `.env`、`*.db`、`*.log`、`data/`、`.venv/`、`node_modules/`、`.coverage`、`.pytest_cache/` 等已在 `.gitignore` 中
- 密码使用 `bcrypt` 哈希存储，不存明文
- 所有写入操作走 JWT 鉴权 + 资源 owner 校验
- 高风险工具（发圈、发广场）走 `pending_actions` 人工审批，不会被 Agent 直接执行

**提交前自检命令**：

```bash
# 确认没有真实密钥被 git 跟踪
git ls-files | xargs grep -lE "sk-[A-Za-z0-9]{40,}|AKIA[0-9A-Z]{16}|-----BEGIN.*PRIVATE KEY"
```

---

## 配置说明

所有配置通过 `backend/.env` 设置，完整选项参见 `backend/.env.example`：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `OPENAI_API_KEY` | 空（Mock 模式）| LLM API Key |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | 支持任意兼容 OpenAI 接口的中转 |
| `OPENAI_MODEL` | `deepseek-v4-flash` | Agent Loop 使用的模型 |
| `FAST_MODEL` | `deepseek-v4-flash` | 快速路径使用的模型 |
| `FAST_PATH_CONFIDENCE_THRESHOLD` | `0.85` | 路由置信度阈值，越高越倾向走 Agent Loop |
| `JWT_SECRET` | `dev-secret-...` | **生产环境务必修改** |
| `SERPER_API_KEY` | 空 | 联网搜索（Serper.dev），不填则 mock |

---

## 核心机制

### 混合路由

每条消息经过三层过滤后决定走哪条路径：

1. **复杂度检测**：正则匹配长句、多步骤、复杂结构 → 直接走 Agent Loop
2. **关键词规则**：「翻译」「总结」等高置信意图 → fast_path
3. **LLM 分类**：低置信或无匹配 → LLM 打 JSON intent，与阈值比较后决策

### 人工审批流（Human-in-the-Loop）

工具声明 `require_approval=True` 后，调用会自动入队到 `pending_actions` 表，通过 WebSocket 通知前端，用户在 UI 中点击「批准/拒绝」后才真正执行。适用于发朋友圈、发广场帖子、群发消息等高风险操作。

### 知识库 RAG

```
上传文档 → 解析（PDF/DOCX/TXT）→ 分块（512 token，64 重叠）
→ Embedding（OpenAI text-embedding-3-small 或 Mock 向量）
→ 存入 SQLite → 余弦相似度检索 → 注入 Agent 上下文
```

---

## API 文档

启动后端后访问 http://localhost:8000/docs 查看完整 Swagger 文档。

主要接口概览：

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/auth/register` | 注册（email + nickname + password）|
| `POST` | `/auth/login` | 登录，返回 JWT |
| `WS` | `/ws?token=<jwt>` | 实时消息通道 |
| `GET` | `/conversations` | 会话列表 |
| `GET` | `/agents` | 我的 Agent 列表 |
| `POST` | `/agents` | 创建 Agent |
| `POST` | `/kb` | 创建知识库 |
| `POST` | `/kb/{id}/documents` | 上传文档 |
| `GET` | `/eval/stats` | 路由分布与延迟统计 |
| `POST` | `/feedback/` | 提交消息反馈（good/bad/retry）|

---

## 常见问题

**Q: 不配置 OpenAI Key 也能运行吗？**

可以。系统自动进入 Mock 模式，Agent 回复为固定模拟文本，知识库 Embedding 使用 MD5 伪向量。适合前端开发和功能演示。

**Q: 支持哪些 LLM？**

任何兼容 OpenAI Chat Completions API 的服务均可，包括 DeepSeek、智谱 GLM、硅基流动、通义千问等，修改 `OPENAI_BASE_URL` 和 `OPENAI_MODEL` 即可。

**Q: 数据存在哪里？**

SQLite 数据库位于项目根目录 `data/app.db`，上传文件位于 `data/uploads/`，均已在 `.gitignore` 中排除，不会被提交。

**Q: 如何重置数据库？**

删除 `data/app.db` 后重启后端即可自动重建所有表结构。

---

## License

MIT
