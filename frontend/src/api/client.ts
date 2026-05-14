/**
 * 改进的API客户端
 * 支持：超时控制、重试机制、错误日志、请求拦截器
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const DEFAULT_TIMEOUT = 10000;
const MAX_RETRIES = 3;
const RETRY_DELAY = 1000;

class ApiClient {
  private baseUrl: string;
  private defaultTimeout: number;
  private maxRetries: number;

  constructor(baseUrl: string, defaultTimeout: number) {
    this.baseUrl = baseUrl;
    this.defaultTimeout = defaultTimeout;
    this.maxRetries = MAX_RETRIES;
  }

  private getAuthToken(): string {
    try {
      const auth = localStorage.getItem('auth-store');
      if (auth) {
        const state = JSON.parse(auth);
        return state.state?.token || '';
      }
    } catch (e) {
      console.warn('Failed to get auth token:', e);
    }
    return '';
  }

  private buildHeaders(options?: any): Record<string, string> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...options?.headers,
    };
    const token = this.getAuthToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  private async fetchWithTimeout(
    url: string,
    init: RequestInit,
    timeout: number
  ): Promise<Response> {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeout);
    try {
      return await fetch(url, { ...init, signal: controller.signal });
    } finally {
      clearTimeout(timeoutId);
    }
  }

  private async executeWithRetry<T>(
    method: string,
    url: string,
    options: any,
    body?: any
  ): Promise<T> {
    const timeout = options?.timeout ?? this.defaultTimeout;
    const retries = options?.retries ?? this.maxRetries;
    const headers = this.buildHeaders(options);

    let lastError: any = null;

    for (let attempt = 0; attempt <= retries; attempt++) {
      try {
        const requestInit: RequestInit = {
          method,
          headers,
          ...(body && { body: JSON.stringify(body) }),
        };

        console.debug(`[API] ${method} ${url} (attempt ${attempt + 1}/${retries + 1})`);

        const response = await this.fetchWithTimeout(
          `${this.baseUrl}${url}`,
          requestInit,
          timeout
        );

        let data: any;
        try {
          const text = await response.text();
          data = text ? JSON.parse(text) : {};
        } catch {
          data = {};
        }

        if (!response.ok) {
          const error = {
            status: response.status,
            message: data?.detail || `HTTP ${response.status}`,
            details: data?.errors || data,
          };

          console.error(`[API] Error: ${error.status} ${error.message}`, error);
          lastError = error;

          if (response.status === 401) {
            localStorage.removeItem("access_token");
            localStorage.removeItem("auth-store");
            window.location.href = "/login";
            throw error;
          }

          if (response.status === 429) {
            const delay = Math.pow(2, attempt) * RETRY_DELAY;
            if (attempt < retries) {
              console.warn(`[API] Rate limited, retrying after ${delay}ms...`);
              await new Promise(resolve => setTimeout(resolve, delay));
              continue;
            }
            throw error;
          }

          if (response.status >= 500) {
            if (attempt < retries) {
              const delay = Math.pow(2, attempt) * RETRY_DELAY;
              console.warn(`[API] Server error, retrying after ${delay}ms...`);
              await new Promise(resolve => setTimeout(resolve, delay));
              continue;
            }
            throw error;
          }

          // 其他 4xx（400/403/404/422 等）直接抛出，不重试
          throw error;
        }

        console.debug(`[API] Success: ${method} ${url}`);
        return data as T;
      } catch (error: any) {
        // 已经被上面分支处理过的业务错误（带 status 字段）：4xx 非 429/5xx 直接抛出，避免无谓重试
        if (error && typeof error.status === "number") {
          const st = error.status;
          const retriable = st === 429 || st >= 500;
          if (!retriable) {
            throw error;
          }
          lastError = error;
        } else if (error instanceof TypeError && error.message === 'Failed to fetch') {
          lastError = new Error('网络连接失败，请检查网络');
        } else if (error instanceof Error && error.name === 'AbortError') {
          lastError = new Error(`请求超时 (${timeout}ms)`);
        } else {
          lastError = error instanceof Error ? error : new Error(String(error));
        }

        if (attempt < retries) {
          const delay = Math.pow(2, attempt) * RETRY_DELAY;
          console.warn(`[API] Retrying after ${delay}ms...`, lastError);
          await new Promise(resolve => setTimeout(resolve, delay));
        }
      }
    }

    throw lastError || new Error('请求失败');
  }

  async get<T = any>(url: string, options?: any): Promise<T> {
    return this.executeWithRetry<T>('GET', url, options);
  }

  async post<T = any>(url: string, body?: any, options?: any): Promise<T> {
    return this.executeWithRetry<T>('POST', url, options, body);
  }

  async put<T = any>(url: string, body?: any, options?: any): Promise<T> {
    return this.executeWithRetry<T>('PUT', url, options, body);
  }

  async delete<T = any>(url: string, options?: any): Promise<T> {
    return this.executeWithRetry<T>('DELETE', url, options);
  }

  async patch<T = any>(url: string, body?: any, options?: any): Promise<T> {
    return this.executeWithRetry<T>('PATCH', url, options, body);
  }

  // 文件上传（multipart/form-data）
  async upload<T = any>(url: string, file: File, fieldName = "file"): Promise<T> {
    const token = this.getAuthToken();
    const form = new FormData();
    form.append(fieldName, file);
    const res = await this.fetchWithTimeout(
      `${this.baseUrl}${url}`,
      {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      },
      this.defaultTimeout
    );
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "上传失败");
    }
    return res.json();
  }

  /**
   * SSE 流式 POST：用于 LLM 流式输出场景。
   * - onDelta(text): 每收到一段增量内容时回调（你应该把它累加到 state 里）
   * - 服务端约定：每条事件格式为 `data: {"delta": "..."}\n\n`，结束发送 `data: [DONE]\n\n`，
   *   出错时发送 `data: {"error": "..."}\n\n` 后再 `[DONE]`
   */
  async postStream(
    url: string,
    body: any,
    onDelta: (text: string) => void,
    options?: { timeout?: number; signal?: AbortSignal },
  ): Promise<void> {
    const headers = this.buildHeaders(options);
    const controller = new AbortController();
    const timeoutMs = options?.timeout ?? 120000;
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
    const signal = options?.signal ?? controller.signal;

    try {
      const response = await fetch(`${this.baseUrl}${url}`, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal,
      });
      if (!response.ok) {
        const errText = await response.text().catch(() => response.statusText);
        if (response.status === 401) {
          localStorage.removeItem("access_token");
          localStorage.removeItem("auth-store");
          window.location.href = "/login";
        }
        throw new Error(`HTTP ${response.status}: ${errText.slice(0, 200)}`);
      }
      const reader = response.body?.getReader();
      if (!reader) throw new Error("浏览器不支持流式读取");
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        // SSE 帧以 \n\n 分隔
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          const line = frame.trim();
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(5).trim();
          if (payload === "[DONE]") return;
          try {
            const evt = JSON.parse(payload);
            if (evt.error) throw new Error(evt.error);
            if (evt.delta) onDelta(evt.delta);
          } catch (e) {
            // 解析失败一般是 chunk 还没拼完整，下一帧再拼
            if (e instanceof Error && e.message && !e.message.startsWith("Unexpected")) {
              throw e;
            }
          }
        }
      }
    } catch (e: any) {
      if (e?.name === "AbortError") {
        throw new Error(`请求超时 (${timeoutMs}ms)`);
      }
      throw e;
    } finally {
      clearTimeout(timeoutId);
    }
  }

  // WebSocket 连接地址
  wsUrl(): string {
    const token = this.getAuthToken();
    const wsBase = this.baseUrl.replace(/^http/, "ws");
    return `${wsBase}/ws${token ? `?token=${token}` : ""}`;
  }
}

export const api = new ApiClient(API_BASE_URL, DEFAULT_TIMEOUT);
