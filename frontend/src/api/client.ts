const BASE = "http://localhost:8000";

function getToken(): string {
  return localStorage.getItem("access_token") || "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    // Token 失效时自动清除并跳转登录页
    if (res.status === 401) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("auth-storage");
      window.location.href = "/login";
    }
    throw new Error(err.detail || "请求失败");
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),

  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),

  // 文件上传（multipart）
  upload: async <T>(path: string, file: File, fieldName = "file"): Promise<T> => {
    const token = getToken();
    const form = new FormData();
    form.append(fieldName, file);
    const res = await fetch(`${BASE}${path}`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "上传失败");
    }
    return res.json();
  },

  wsUrl: (token?: string) => {
    const t = token || getToken();
    return `ws://localhost:8000/ws${t ? `?token=${t}` : ""}`;
  },
};
