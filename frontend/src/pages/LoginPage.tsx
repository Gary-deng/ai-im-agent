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

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setError("");
    if (!email.trim()) {
      setError("请填写邮箱");
      return;
    }
    if (!password) {
      setError("请填写密码");
      return;
    }
    if (password.length < 6) {
      setError("密码至少 6 位");
      return;
    }
    if (mode === "register" && !nickname.trim()) {
      setError("请填写昵称");
      return;
    }
    setLoading(true);
    try {
      if (mode === "register") {
        const res = await api.post<any>("/auth/register", {
          email: email.trim(),
          nickname: nickname.trim(),
          password,
        });
        setAuth(res.user, res.access_token);
      } else {
        const res = await api.post<any>("/auth/login", {
          email: email.trim(),
          password,
        });
        setAuth(res.user, res.access_token);
      }
      navigate("/");
    } catch (e: any) {
      const msg: string = e?.message || "请求失败";
      // 把后端返回的细节翻译成用户友好的中文
      if (msg.includes("Failed to fetch") || msg.includes("网络连接失败")) {
        setError("无法连接后端，请确认 http://localhost:8000 已启动");
      } else if (msg.includes("401") || /密码|password/i.test(msg)) {
        setError("邮箱或密码不正确");
      } else if (msg.includes("409") || /已存在|exists/i.test(msg)) {
        setError("该邮箱已被注册，请直接登录");
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-logo">
          <span className="logo-icon">🤖</span>
          <h1>AI-IM Agent</h1>
          <p>企业级 IM × 多 Agent 协作平台</p>
        </div>

        <div className="login-tabs">
          <button
            type="button"
            className={mode === "login" ? "active" : ""}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            登录
          </button>
          <button
            type="button"
            className={mode === "register" ? "active" : ""}
            onClick={() => {
              setMode("register");
              setError("");
            }}
          >
            注册
          </button>
        </div>

        <form className="login-form" onSubmit={submit} autoComplete="on">
          <input
            type="email"
            placeholder="邮箱"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            autoFocus
          />
          {mode === "register" && (
            <input
              type="text"
              placeholder="昵称（显示给其他用户）"
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              autoComplete="nickname"
              maxLength={32}
            />
          )}
          <input
            type="password"
            placeholder={mode === "register" ? "密码（至少 6 位）" : "密码"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            minLength={6}
          />

          {error && <div className="login-error">{error}</div>}

          <button type="submit" disabled={loading}>
            {loading ? "处理中…" : mode === "login" ? "登 录" : "创建账号"}
          </button>
        </form>

        <p className="login-hint">
          {mode === "login" ? "还没有账号？" : "已有账号？"}
          <span
            className="login-switch"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError("");
            }}
          >
            {mode === "login" ? "立即注册" : "去登录"}
          </span>
        </p>

        <div className="login-tip">
          演示账号：<code>user2@test.com</code> · 密码 <code>Pass1234</code>
        </div>
      </div>
    </div>
  );
}
