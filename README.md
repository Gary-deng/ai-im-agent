# AI-IM Agent v4 (Hybrid Router)

这是按 `plan-v4` 落地的首版可运行工程骨架，已包含：

- 混合路由：`fast_path` + `agent_loop`
- v4 五项重点：并发 KB、流式输出、会话状态路由、反馈回路、分类防注入
- FastAPI + WebSocket 后端
- React + Vite 前端

## 目录

- 后端：`backend/`
- 前端：`frontend/`
- 规划文档：`docs/plan-v1.md` 到 `docs/plan-v4.md`

## 启动后端

在项目根目录执行：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
copy backend\.env.example backend\.env
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

## 启动前端

```powershell
cd frontend
npm install
npm run dev
```

浏览器打开：`http://localhost:5173`

## API

- 健康检查：`GET /health`
- WebSocket：`ws://localhost:8000/ws/chat`
- 反馈：`POST /feedback/`
- 评测：`GET /eval/stats`
- 评测日志：`GET /eval/logs`

## 测试

```powershell
.\.venv\Scripts\python.exe tests\test_classifier.py
.\.venv\Scripts\python.exe tests\test_fast_path.py
.\.venv\Scripts\python.exe tests\test_agent_loop.py
```

## 当前说明

本次先完成了端到端可运行骨架，方便你马上开始联调和迭代。
后续可继续补强：

- 真正的 OpenAI 流式调用（当前快速路径先做了本地分词流式）
- 更细粒度的 Agent Loop 工具调用链
- 更完整的 EvalPanel 图表和路由质量分析
