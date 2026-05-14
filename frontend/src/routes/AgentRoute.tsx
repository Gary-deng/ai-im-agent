import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { AgentCard } from "../components/agent/AgentCard";
import { AgentCreateWizard } from "../components/agent/AgentCreateWizard";
import { KbUploader } from "../components/agent/KbUploader";
import { useAgentStore, Agent, ProviderMeta, ToolMeta } from "../stores/agentStore";
import { useChatStore } from "../stores/chatStore";
import { api } from "../api/client";

interface SeedResult {
  demo_users: { name: string; email: string; password: string }[];
  dev_group: { group_id: string; conversation_id: string };
  sales_group: { group_id: string; conversation_id: string };
  moments_created: number;
  plaza_posts_created: number;
  tip: Record<string, string>;
}

type Panel = "list" | "config" | "kb" | "logs" | "analytics" | "playground";

interface AgentStats {
  total_calls: number;
  avg_latency_ms: number;
  feedback: Record<string, number>;
  daily_calls: { date: string; count: number }[];
}

export function AgentRoute() {
  const navigate = useNavigate();
  const { agents, loading, fetchAgents, updateAgent, deleteAgent, togglePause, fetchBuilderMeta } = useAgentStore();
  const { setActiveConv } = useChatStore();
  const [showWizard, setShowWizard] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState<Agent | null>(null);
  const [panel, setPanel] = useState<Panel>("list");
  const [configForm, setConfigForm] = useState<Partial<Agent>>({});
  const [saving, setSaving] = useState(false);
  const [logs, setLogs] = useState<any[]>([]);
  const [stats, setStats] = useState<AgentStats | null>(null);
  const [playgroundInput, setPlaygroundInput] = useState("");
  const [playgroundOutput, setPlaygroundOutput] = useState("");
  const [playgroundRunning, setPlaygroundRunning] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [seedResult, setSeedResult] = useState<SeedResult | null>(null);
  const [fixing, setFixing] = useState(false);
  const [fixResult, setFixResult] = useState<string>("");
  // 动态加载：当前 LLM provider + 全部工具元数据（用于配置面板）
  const [provider, setProvider] = useState<ProviderMeta | null>(null);
  const [toolMetas, setToolMetas] = useState<ToolMeta[]>([]);

  useEffect(() => {
    fetchAgents();
    // 拉取 builder meta（provider + tools），供详情页配置面板使用
    fetchBuilderMeta().then((meta) => {
      setProvider(meta.provider);
      setToolMetas(meta.tools);
    }).catch(() => {});
  }, []);

  const openConfig = (agent: Agent) => {
    setSelectedAgent(agent);
    setConfigForm({ ...agent });
    setPanel("config");
  };

  const saveConfig = async () => {
    if (!selectedAgent) return;
    setSaving(true);
    try {
      await updateAgent(selectedAgent.id, configForm);
      setSelectedAgent((a) => (a ? { ...a, ...configForm } : a));
    } finally {
      setSaving(false);
    }
  };

  const openChat = async (agent: Agent) => {
    try {
      const conv = await api.post<any>("/conversations/agent", { agent_id: agent.id });
      setActiveConv(conv.id);
      navigate("/chat");
    } catch {
      navigate("/chat");
    }
  };

  const fetchLogs = async (agentId: string) => {
    try {
      const res = await api.get<any[]>(`/eval/logs?limit=50&agent_id=${agentId}`);
      setLogs(res);
    } catch {}
    setPanel("logs");
  };

  const fetchStats = async (agentId: string) => {
    try {
      const res = await api.get<AgentStats>(`/eval/agent-stats/${agentId}`);
      setStats(res);
    } catch {}
    setPanel("analytics");
  };

  const runPlayground = async () => {
    if (!selectedAgent || !playgroundInput.trim()) return;
    setPlaygroundRunning(true);
    setPlaygroundOutput("");
    let hasReceivedAnyChunk = false;
    try {
      await api.postStream(
        "/agents/playground/stream",
        {
          agent_id: selectedAgent.id,
          message: playgroundInput,
          system_prompt: configForm.system_prompt || undefined,
        },
        (delta) => {
          hasReceivedAnyChunk = true;
          setPlaygroundOutput((prev) => prev + delta);
        },
        { timeout: 120000 },
      );
      if (!hasReceivedAnyChunk) {
        setPlaygroundOutput("（无回复）");
      }
    } catch (e: any) {
      setPlaygroundOutput((prev) => prev + (prev ? "\n\n" : "") + `❌ 错误：${e.message}`);
    } finally {
      setPlaygroundRunning(false);
    }
  };

  const PANEL_LABELS: Record<Panel, string> = {
    list: "",
    config: "⚙️ 配置",
    kb: "📚 知识库",
    logs: "📋 日志",
    analytics: "📊 分析",
    playground: "🧪 试用对话",
  };

  if (panel !== "list" && selectedAgent) {
    return (
      <div className="agent-detail">
        <div className="detail-header">
          <button onClick={() => setPanel("list")} className="back-btn">← 返回</button>
          <h2>{selectedAgent.name}</h2>
          <div className="detail-tabs">
            {(["config", "kb", "logs", "analytics", "playground"] as Panel[]).map((p) => (
              <button
                key={p}
                className={panel === p ? "active" : ""}
                onClick={() => {
                  setPanel(p);
                  if (p === "logs") fetchLogs(selectedAgent.id);
                  if (p === "analytics") fetchStats(selectedAgent.id);
                }}
              >
                {PANEL_LABELS[p]}
              </button>
            ))}
          </div>
        </div>

        {/* 配置面板 */}
        {panel === "config" && (
          <div className="config-form">
            <label>名称</label>
            <input value={configForm.name || ""} onChange={(e) => setConfigForm({ ...configForm, name: e.target.value })} />

            <label>简介</label>
            <input value={configForm.description || ""} onChange={(e) => setConfigForm({ ...configForm, description: e.target.value })} />

            <label>欢迎语</label>
            <input value={configForm.welcome_message || ""} onChange={(e) => setConfigForm({ ...configForm, welcome_message: e.target.value })} />

            <label>系统提示词</label>
            <textarea rows={8} value={configForm.system_prompt || ""} onChange={(e) => setConfigForm({ ...configForm, system_prompt: e.target.value })} />

            <label>
              模型
              {provider && (
                <span style={{ marginLeft: 8, color: "#8b8b8b", fontSize: 12, fontWeight: "normal" }}>
                  当前接入：{provider.provider_label}
                </span>
              )}
            </label>
            <select
              value={configForm.model_id || provider?.current || ""}
              onChange={(e) => setConfigForm({ ...configForm, model_id: e.target.value })}
            >
              {(provider?.models || []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                  {m.id === provider?.current ? "（推荐）" : ""}
                </option>
              ))}
              {/* 兜底：configForm.model_id 不在 provider.models 列表里时也要能显示 */}
              {provider && configForm.model_id && !provider.models.some((m) => m.id === configForm.model_id) && (
                <option value={configForm.model_id}>{configForm.model_id}（当前设置 · 不在推荐清单）</option>
              )}
              {!provider && (
                <option value="">（模型清单加载中…）</option>
              )}
            </select>

            <label>温度 ({(configForm.temperature ?? 0.2).toFixed(2)})</label>
            <input type="range" min={0} max={1} step={0.05}
              value={configForm.temperature ?? 0.2}
              onChange={(e) => setConfigForm({ ...configForm, temperature: parseFloat(e.target.value) })}
            />

            <label>最大 Token 数</label>
            <input type="number" min={100} max={4000}
              value={configForm.max_tokens ?? 700}
              onChange={(e) => setConfigForm({ ...configForm, max_tokens: parseInt(e.target.value) })}
            />

            <label>每日调用上限（0=不限）</label>
            <input type="number" min={0}
              value={(configForm as any).daily_quota ?? 0}
              onChange={(e) => setConfigForm({ ...configForm, daily_quota: parseInt(e.target.value) } as any)}
            />

            <div className="check-group">
              <label className="check-label">
                <input type="checkbox" checked={!!configForm.web_search_enabled}
                  onChange={(e) => setConfigForm({ ...configForm, web_search_enabled: e.target.checked })} />
                开启联网搜索
              </label>
              <label className="check-label">
                <input type="checkbox" checked={!!configForm.kb_must_cite}
                  onChange={(e) => setConfigForm({ ...configForm, kb_must_cite: e.target.checked })} />
                强制知识库引用
              </label>
              <label className="check-label">
                <input type="checkbox" checked={configForm.visibility === "public"}
                  onChange={(e) => setConfigForm({ ...configForm, visibility: e.target.checked ? "public" : "private" })} />
                公开（可被其他用户使用）
              </label>
            </div>

            <label>
              工具权限
              <span style={{ marginLeft: 8, color: "#8b8b8b", fontSize: 12, fontWeight: "normal" }}>
                勾选后 Agent 才能调用对应能力；带 ⚠️ 表示高风险，建议开启「需审批」
              </span>
            </label>
            <div className="tools-config">
              {toolMetas.length === 0 && (
                <p style={{ color: "#999", fontSize: 13 }}>工具列表加载中…</p>
              )}
              {toolMetas.map((tool) => {
                const checked = !!(configForm.tools_config as Record<string, boolean>)?.[tool.key];
                const isHighRisk = tool.risk_level === "high";
                return (
                  <label
                    key={tool.key}
                    className="check-label"
                    title={tool.description}
                    style={{
                      display: "flex",
                      alignItems: "flex-start",
                      gap: 8,
                      padding: "8px 10px",
                      border: "1px solid #eee",
                      borderRadius: 6,
                      background: checked ? "#f5f3ff" : "#fff",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      style={{ marginTop: 3 }}
                      onChange={(e) =>
                        setConfigForm({
                          ...configForm,
                          tools_config: {
                            ...(configForm.tools_config as Record<string, boolean>),
                            [tool.key]: e.target.checked,
                          },
                        })
                      }
                    />
                    <span style={{ display: "flex", flexDirection: "column", flex: 1 }}>
                      <span style={{ fontWeight: 500 }}>
                        {isHighRisk ? "⚠️ " : ""}
                        {tool.label}
                        {tool.require_approval && (
                          <span style={{ marginLeft: 6, fontSize: 11, color: "#dc6803" }}>需审批</span>
                        )}
                      </span>
                      <span style={{ fontSize: 12, color: "#666", marginTop: 2 }}>{tool.description}</span>
                    </span>
                  </label>
                );
              })}
            </div>

            <button className="btn-primary" onClick={saveConfig} disabled={saving}>
              {saving ? "保存中…" : "保存配置"}
            </button>
          </div>
        )}

        {/* 知识库面板 */}
        {panel === "kb" && (
          <KbUploader
            selectedKbIds={configForm.kb_ids || []}
            onKbSelected={(ids) => setConfigForm({ ...configForm, kb_ids: ids })}
          />
        )}

        {/* 日志面板 */}
        {panel === "logs" && (
          <div className="log-list">
            <h4>最近调用日志（{selectedAgent.name}）</h4>
            {logs.length === 0 && <p className="log-empty">暂无日志</p>}
            {logs.map((log, i) => (
              <div key={i} className="log-item">
                <div className="log-row">
                  <span className="log-route">{log.route || "agent"}</span>
                  <span className="log-latency">{log.total_latency_ms?.toFixed(0)} ms</span>
                  <span className={`log-feedback ${log.user_feedback || "none"}`}>{log.user_feedback || "-"}</span>
                  <span className="log-time">{log.created_at?.slice(0, 16)}</span>
                </div>
                {log.user_message && (
                  <div className="log-msg">Q: {log.user_message?.slice(0, 80)}</div>
                )}
                {log.agent_reply && (
                  <div className="log-reply">A: {log.agent_reply?.slice(0, 80)}</div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* 分析面板 */}
        {panel === "analytics" && stats && (
          <div className="analytics-panel">
            <div className="stats-cards">
              <div className="stat-card">
                <div className="stat-value">{stats.total_calls}</div>
                <div className="stat-label">总调用次数</div>
              </div>
              <div className="stat-card">
                <div className="stat-value">{stats.avg_latency_ms.toFixed(0)}ms</div>
                <div className="stat-label">平均响应时延</div>
              </div>
              <div className="stat-card">
                <div className="stat-value" style={{ color: "#22c55e" }}>{stats.feedback?.good || 0}</div>
                <div className="stat-label">👍 好评</div>
              </div>
              <div className="stat-card">
                <div className="stat-value" style={{ color: "#ef4444" }}>{stats.feedback?.bad || 0}</div>
                <div className="stat-label">👎 差评</div>
              </div>
            </div>

            <h4>近7日调用趋势</h4>
            <div className="daily-chart">
              {stats.daily_calls.length === 0 && <p className="log-empty">暂无数据</p>}
              {[...stats.daily_calls].reverse().map((d) => {
                const maxCount = Math.max(...stats.daily_calls.map((x) => x.count), 1);
                return (
                  <div key={d.date} className="chart-bar-wrap">
                    <div className="chart-bar" style={{ height: `${(d.count / maxCount) * 80}px` }} title={`${d.count}次`} />
                    <div className="chart-label">{d.date?.slice(5)}</div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
        {panel === "analytics" && !stats && <p className="log-empty">加载中…</p>}

        {/* Playground 面板 */}
        {panel === "playground" && (
          <div className="playground-panel">
            <p className="playground-desc">
              在此直接测试 Agent 的回复效果，不影响正式对话记录。
            </p>
            <label>系统提示词（实时生效）</label>
            <textarea
              className="pg-prompt"
              rows={5}
              value={configForm.system_prompt || ""}
              onChange={(e) => setConfigForm({ ...configForm, system_prompt: e.target.value })}
              placeholder="修改系统提示词后直接测试效果…"
            />
            <label>测试消息</label>
            <div className="pg-input-row">
              <input
                className="form-input"
                value={playgroundInput}
                onChange={(e) => setPlaygroundInput(e.target.value)}
                placeholder="输入测试消息…"
                onKeyDown={(e) => e.key === "Enter" && runPlayground()}
              />
              <button className="btn-primary" onClick={runPlayground} disabled={playgroundRunning}>
                {playgroundRunning ? "运行中…" : "▶ 运行"}
              </button>
            </div>
            {(playgroundOutput || playgroundRunning) && (
              <div className="pg-output">
                <div className="pg-output-label">
                  Agent 回复
                  {playgroundRunning && (
                    <span className="pg-streaming-dot">● 正在流式输出…</span>
                  )}
                </div>
                <div className="pg-output-content">
                  {playgroundOutput || <span style={{ color: "#94a3b8" }}>正在等待回复…</span>}
                </div>
              </div>
            )}
            <p style={{ marginTop: 16, fontSize: 12, color: "#8b8b8b" }}>
              提示：这里修改的系统提示词仅用于试用，不会保存。如要永久保存，请到「⚙️ 配置」tab 保存。
            </p>
          </div>
        )}
      </div>
    );
  }

  const handleSeed = async (reset = false) => {
    const msg = reset
      ? "⚠️ 将先清空 4 个演示群和 4 个演示私聊的所有历史消息，然后重新生成完整数据集（约 340 条消息）。\n\n确认继续？"
      : "将生成演示用户、群聊消息、朋友圈、广场帖子（约 340 条消息，幂等追加）。\n\n确认继续？";
    if (!confirm(msg)) return;
    setSeeding(true);
    try {
      const url = reset ? "/demo/seed?reset=true" : "/demo/seed";
      const result = await api.post<SeedResult>(url, {});
      setSeedResult(result);
    } catch (e: any) {
      alert(`生成失败: ${e.message}`);
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="agent-route">
      <div className="agent-route-header">
        <h2>Agent 中心</h2>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            className="btn-secondary"
            onClick={() => handleSeed(false)}
            disabled={seeding}
            title="一键生成演示数据（4 群 + 4 私聊 + 朋友圈 + 广场，约 340 条消息）"
          >
            {seeding ? "生成中…" : "🎬 生成演示数据"}
          </button>
          <button
            className="btn-secondary"
            onClick={() => handleSeed(true)}
            disabled={seeding}
            title="清空演示群/私聊消息后重新生成（用于把旧 seed 升级到新版完整数据）"
            style={{ opacity: 0.75 }}
          >
            🔁 重置并重新生成
          </button>
          <button
            className="fix-agents-btn"
            disabled={fixing}
            title="修复 Agent 工具权限（运营发朋友圈、销售发广场、总结群聊）"
            onClick={async () => {
              setFixing(true);
              setFixResult("");
              try {
                const res = await api.post<any>("/demo/fix-agents", {});
                const names = res.updated?.map((a: any) => a.name).join("、") || "无";
                setFixResult(`✅ 已修复：${names}`);
                await fetchAgents();
              } catch (e: any) {
                setFixResult(`❌ ${e.message}`);
              } finally {
                setFixing(false);
              }
            }}
          >
            {fixing ? "修复中…" : "🔧 修复 Agent 工具"}
          </button>
          <button
            className="fix-agents-btn"
            disabled={fixing}
            title="把所有 Agent 的 model_id 同步为当前后端配置的模型（切换 LLM provider 后必点）"
            onClick={async () => {
              setFixing(true);
              setFixResult("");
              try {
                const res = await api.post<any>("/demo/sync-model", {});
                setFixResult(`✅ 已同步 ${res.updated_count} 个 Agent 的模型为 ${res.target_model}`);
                await fetchAgents();
              } catch (e: any) {
                setFixResult(`❌ ${e.message}`);
              } finally {
                setFixing(false);
              }
            }}
          >
            🔄 同步 Agent 模型
          </button>
          <button className="btn-primary" onClick={() => setShowWizard(true)}>
            + 新建 Agent
          </button>
        </div>
      </div>

      {/* 修复结果提示 */}
      {fixResult && (
        <div className="fix-result">{fixResult} <button onClick={() => setFixResult("")} style={{ marginLeft: 8, color: "#7c3aed" }}>✕</button></div>
      )}

      {/* 演示数据生成结果卡片 */}
      {seedResult && (
        <div className="seed-result-card">
          <div className="seed-result-header">
            <span>🎉 演示数据生成成功！</span>
            <button onClick={() => setSeedResult(null)}>✕</button>
          </div>
          <div className="seed-result-body">
            <div className="seed-section">
              <strong>🧑‍💻 演示账号（密码均为 demo1234）</strong>
              <div className="seed-users">
                {seedResult.demo_users?.map((u) => (
                  <div key={u.email} className="seed-user-tag">{u.name} · {u.email}</div>
                ))}
              </div>
            </div>
            <div className="seed-section">
              <strong>📖 演示路径</strong>
              <div className="seed-tips">
                {Object.entries(seedResult.tip || {}).filter(([k]) => k !== "demo账号").map(([k, v]) => (
                  <div key={k} className="seed-tip-item">
                    <span className="seed-tip-key">{k}</span>
                    <span className="seed-tip-val">{v}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="seed-stats">
              <span>朋友圈：{seedResult.moments_created} 条</span>
              <span>广场帖子：{seedResult.plaza_posts_created} 条</span>
              <span>群聊：2 个（含历史消息）</span>
            </div>
          </div>
        </div>
      )}

      {loading && <div className="loading">加载中…</div>}

      <div className="agent-grid">
        {agents.filter((a) => a.status !== "deleted").map((agent) => (
          <AgentCard
            key={agent.id}
            agent={agent}
            onClick={() => openConfig(agent)}
            onChat={() => openChat(agent)}
            onToggle={() => togglePause(agent.id)}
            onDelete={async () => {
              if (confirm(`确认删除「${agent.name}」？`)) {
                await deleteAgent(agent.id);
              }
            }}
          />
        ))}
        {!loading && agents.filter((a) => a.status !== "deleted").length === 0 && (
          <div className="agent-empty">
            <div className="empty-icon">🤖</div>
            <h3>还没有 Agent</h3>
            <p>点击「新建 Agent」创建你的第一个智能助手</p>
            <button className="btn-primary" onClick={() => setShowWizard(true)}>
              立即创建
            </button>
          </div>
        )}
      </div>

      {showWizard && (
        <AgentCreateWizard
          onClose={() => setShowWizard(false)}
          onCreated={() => {
            setShowWizard(false);
            fetchAgents();
          }}
        />
      )}
    </div>
  );
}
