import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuthStore } from "../stores/authStore";

export function LoginPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [nickname, setNickname] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async () => {
    setError("");
    setLoading(true);
    try {
      if (mode === "register") {
        const res = await api.post<any>("/auth/register", { email, nickname, password });
        setAuth(res.user, res.access_token);
      } else {
        const res = await api.post<any>("/auth/login", { email, password });
        setAuth(res.user, res.access_token);
      }
      navigate("/");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-logo">🤖 AI-IM Agent</div>
        <h2>{mode === "login" ? "欢迎回来" : "创建账号"}</h2>

        <div className="auth-tabs">
          <button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>登录</button>
          <button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>注册</button>
        </div>

        <div className="form-group">
          <input
            type="email" placeholder="邮箱" value={email}
            onChange={(e) => setEmail(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()}
          />
        </div>
        {mode === "register" && (
          <div className="form-group">
            <input
              type="text" placeholder="昵称" value={nickname}
              onChange={(e) => setNickname(e.target.value)}
            />
          </div>
        )}
        <div className="form-group">
          <input
            type="password" placeholder="密码（至少6位）" value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()}
          />
        </div>

        {error && <div className="auth-error">{error}</div>}

        <button className="auth-submit" onClick={submit} disabled={loading}>
          {loading ? "处理中..." : mode === "login" ? "登录" : "注册"}
        </button>

        <p className="auth-hint">
          {mode === "login" ? "没有账号？" : "已有账号？"}
          <span onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? " 立即注册" : " 去登录"}
          </span>
        </p>
      </div>
    </div>
  );
}
