import { BrowserRouter, Routes, Route, NavLink, Navigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { useAuthStore } from "./stores/authStore";
import { LoginPage } from "./pages/LoginPage";
import { ChatRoute } from "./routes/ChatRoute";
import { ContactsRoute } from "./routes/ContactsRoute";
import { AgentRoute } from "./routes/AgentRoute";
import { MomentsRoute } from "./routes/MomentsRoute";
import { PlazaRoute } from "./routes/PlazaRoute";
import { SmartSummaryRoute } from "./routes/SmartSummaryRoute";

interface LLMStatus {
  llm_mode: "real" | "mock";
  llm_model: string;
  base_url?: string;
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user } = useAuthStore();
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function MainLayout() {
  const { user, logout } = useAuthStore();
  const [llmStatus, setLlmStatus] = useState<LLMStatus | null>(null);
  const [showLlmTip, setShowLlmTip] = useState(false);

  useEffect(() => {
    fetch("http://localhost:8000/health")
      .then((r) => r.json())
      .then((d) => setLlmStatus({ llm_mode: d.llm_mode, llm_model: d.llm_model, base_url: d.base_url }))
      .catch(() => {});
  }, []);

  const NAV = [
    { to: "/chat",     icon: "💬", label: "消息" },
    { to: "/contacts", icon: "👥", label: "联系人" },
    { to: "/agent",    icon: "🤖", label: "Agent" },
    { to: "/moments",  icon: "📸", label: "朋友圈" },
    { to: "/plaza",    icon: "🏛️", label: "广场" },
    { to: "/summary",  icon: "📝", label: "智能总结" },
  ];

  return (
    <div className="app-layout">
      {/* 左侧导航栏 */}
      <nav className="side-nav">
        <div className="nav-logo">AI-IM</div>
        <div className="nav-links">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            >
              <span className="nav-icon">{n.icon}</span>
              <span className="nav-label">{n.label}</span>
            </NavLink>
          ))}
        </div>
        <div className="nav-user" onClick={logout} title="点击退出登录">
          <div className="user-avatar">{user?.nickname?.charAt(0) || "?"}</div>
          <span className="user-name">{user?.nickname}</span>
          <span className="logout-hint">退出</span>
        </div>
      </nav>

      {/* 右侧内容区 */}
      <main className="app-main">
        {/* 模型状态横幅 */}
        {llmStatus && (
          <div
            className={`llm-status-bar ${llmStatus.llm_mode === "mock" ? "mock" : "real"}`}
            onClick={() => setShowLlmTip((v) => !v)}
            title="点击查看详情"
          >
            <span className="llm-dot" />
            <span>
              {llmStatus.llm_mode === "real"
                ? `🟢 真实 LLM · ${llmStatus.llm_model}`
                : "🟡 Mock 模式 · 未配置 API Key，Agent 回复为模拟内容"}
            </span>
            {llmStatus.llm_mode === "mock" && (
              <span className="llm-help">如何配置 →</span>
            )}
          </div>
        )}
        {showLlmTip && llmStatus?.llm_mode === "mock" && (
          <div className="llm-tip-card">
            <strong>如何启用真实 LLM？</strong>
            <p>在项目根目录的 <code>.env</code> 文件中添加：</p>
            <pre>{`# OpenAI 官方
OPENAI_API_KEY=sk-xxxxxxxx

# 或国内中转（如 智谱、硅基流动等）
OPENAI_API_KEY=你的key
OPENAI_BASE_URL=https://你的中转地址/v1
OPENAI_MODEL=glm-4-flash`}</pre>
            <p>保存后重启后端即可。</p>
            <button onClick={() => setShowLlmTip(false)}>知道了</button>
          </div>
        )}

        <div className="routes-container">
          <Routes>
            <Route path="/chat"     element={<ChatRoute />} />
            <Route path="/contacts" element={<ContactsRoute />} />
            <Route path="/agent"    element={<AgentRoute />} />
            <Route path="/moments"  element={<MomentsRoute />} />
            <Route path="/plaza"    element={<PlazaRoute />} />
            <Route path="/summary"  element={<SmartSummaryRoute />} />
            <Route path="*"         element={<Navigate to="/chat" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/*"
          element={
            <RequireAuth>
              <MainLayout />
            </RequireAuth>
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
