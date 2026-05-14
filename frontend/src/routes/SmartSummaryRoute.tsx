import { useEffect, useState, useRef, useCallback } from "react";
import { useSummaryStore, SummarySession, SummaryMessage, SummarySource } from "../stores/summaryStore";
import { api } from "../api/client";

type PageView = "list" | "detail";

export function SmartSummaryRoute() {
  const {
    sessions, activeSessionId, messages, loading, generating, chatBusy,
    fetchSessions, createSession, fetchSession, generateSummary, sendMessage,
    inviteUsers, deleteSession, setActiveSession,
  } = useSummaryStore();

  const [view, setView] = useState<PageView>("list");
  const [showCreate, setShowCreate] = useState(false);
  const [showInvite, setShowInvite] = useState(false);
  const [createStep, setCreateStep] = useState<"type" | "config">("type");
  const [createForm, setCreateForm] = useState({
    title: "",
    source_type: "conversation" as string,
    source_ids: [] as string[],
    source_names: [] as string[],
    invite_user_ids: [] as string[],
  });
  const [sources, setSources] = useState<SummarySource[]>([]);
  const [allUsers, setAllUsers] = useState<any[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesError, setSourcesError] = useState("");
  const [chatInput, setChatInput] = useState("");
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([]);
  const [selectedInviteIds, setSelectedInviteIds] = useState<string[]>([]);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const activeSession = sessions.find((s) => s.id === activeSessionId);
  const activeMsgs = activeSessionId ? (messages[activeSessionId] || activeSession?.messages || []) : [];

  // 初始化
  useEffect(() => {
    fetchSessions();
  }, []);

  // 自动滚动聊天区域
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeMsgs, activeSession?.summary_content]);

  // 加载可用来源和用户
  const loadSourcesAndUsers = useCallback(async () => {
    setSourcesLoading(true);
    setSourcesError("");
    try {
      const [srcData, userData] = await Promise.all([
        api.get<{ conversations: SummarySource[]; groups: SummarySource[] }>("/summary/sources"),
        api.get<any[]>("/users"),
      ]);
      const convSources = (srcData.conversations || []).map((c: any) => ({
        ...c, source_type: c.type === "group" || c.source_type === "group" ? "group" : "conversation",
      }));
      const groupSources = (srcData.groups || []).map((g: any) => ({
        ...g, source_type: "group",
      }));
      const merged = [...convSources];
      for (const g of groupSources) {
        if (!merged.find((m) => m.id === g.id)) merged.push(g);
      }
      setSources(merged);
      setAllUsers(Array.isArray(userData) ? userData : []);
    } catch (err: any) {
      console.error("加载来源失败", err);
      setSourcesError(err?.message || "加载失败，请确认已创建会话或群聊");
    } finally {
      setSourcesLoading(false);
    }
  }, []);

  // ── 创建总结 ──────────────────────────────────────
  const openCreate = async () => {
    setShowCreate(true);
    setCreateStep("type");
    setCreateForm({ title: "", source_type: "conversation", source_ids: [], source_names: [], invite_user_ids: [] });
    setSelectedSourceIds([]);
    setSelectedInviteIds([]);
    await loadSourcesAndUsers();
  };

  const handleCreate = async () => {
    if (!createForm.title.trim()) return;
    const session = await createSession({
      title: createForm.title.trim(),
      source_type: createForm.source_type,
      source_ids: createForm.source_ids,
      source_names: createForm.source_names,
      invite_user_ids: createForm.invite_user_ids,
    });
    if (session) {
      setShowCreate(false);
      setView("detail");
      setActiveSession(session.id);
      // 自动生成总结
      if (session.source_type !== "free" || session.source_ids.length > 0) {
        generateSummary(session.id);
      }
    }
  };

  // ── 来源选择逻辑 ──────────────────────────────────
  const toggleSource = (src: SummarySource) => {
    setSelectedSourceIds((prev) => {
      if (prev.includes(src.id)) {
        return prev.filter((id) => id !== src.id);
      }
      return [...prev, src.id];
    });
  };

  const confirmSources = () => {
    const selected = sources.filter((s) => selectedSourceIds.includes(s.id));
    setCreateForm((f) => ({
      ...f,
      source_ids: selected.map((s) => s.id),
      source_names: selected.map((s) => s.name || "未命名"),
    }));
    setCreateStep("config");
  };

  // ── 邀请逻辑 ──────────────────────────────────────
  const toggleInvite = (userId: string) => {
    setSelectedInviteIds((prev) => {
      if (prev.includes(userId)) return prev.filter((id) => id !== userId);
      return [...prev, userId];
    });
  };

  const confirmInvites = () => {
    setCreateForm((f) => ({ ...f, invite_user_ids: selectedInviteIds }));
    setShowInvite(false);
    loadSourcesAndUsers();
  };

  // ── 操作 ──────────────────────────────────────────
  const handleSendChat = async () => {
    if (!chatInput.trim() || !activeSessionId) return;
    const input = chatInput.trim();
    setChatInput("");
    // 如果没有总结内容且来源为 free，先触发一次生成
    if (!activeSession?.summary_content && activeSession?.source_type === "free") {
      await sendMessage(activeSessionId, input);
      await generateSummary(activeSessionId);
    } else {
      await sendMessage(activeSessionId, input);
    }
  };

  const handleRegenerate = () => {
    if (activeSessionId) generateSummary(activeSessionId);
  };

  const handleCopy = () => {
    if (activeSession?.summary_content) {
      navigator.clipboard.writeText(activeSession.summary_content)
        .then(() => alert("已复制到剪贴板"))
        .catch(() => alert("复制失败"));
    }
  };

  const openSession = async (s: SummarySession) => {
    setActiveSession(s.id);
    setView("detail");
    await fetchSession(s.id);
  };

  const backToList = () => {
    setView("list");
    setActiveSession(null);
  };

  // ── 工具函数 ──────────────────────────────────────
  const formatTime = (ts: string) => {
    const d = new Date(ts);
    const now = new Date();
    const diff = now.getTime() - d.getTime();
    if (diff < 60000) return "刚刚";
    if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`;
    return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}`;
  };

  const statusLabel = (status: string) => {
    switch (status) {
      case "pending": return { text: "待生成", cls: "pending" };
      case "generating": return { text: "生成中...", cls: "generating" };
      case "completed": return { text: "已完成", cls: "completed" };
      case "failed": return { text: "失败", cls: "failed" };
      default: return { text: status, cls: "" };
    }
  };

  const sourceDesc = (s: SummarySession) => {
    if (s.source_type === "free") return "自由主题";
    const names = s.source_names || [];
    if (names.length === 0) return "未指定来源";
    if (names.length === 1) return `来自与 ${names[0]} 的聊天`;
    return `来自 ${names.length} 个对话`;
  };

  const renderMarkdown = (text: string) => {
    // 简单的 Markdown 渲染
    const lines = text.split("\n");
    const elements: JSX.Element[] = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (line.startsWith("## ")) {
        elements.push(<h3 key={i} className="summary-md-h3">{line.slice(3)}</h3>);
      } else if (line.startsWith("### ")) {
        elements.push(<h4 key={i} className="summary-md-h4">{line.slice(4)}</h4>);
      } else if (line.startsWith("**") && line.endsWith("**") && line.length < 30) {
        elements.push(<h4 key={i} className="summary-md-h4">{line.replace(/\*\*/g, "")}</h4>);
      } else if (line.startsWith("- **")) {
        elements.push(<p key={i} className="summary-md-item">{renderInlineMarkdown(line.slice(2))}</p>);
      } else if (line.startsWith("- ")) {
        elements.push(<p key={i} className="summary-md-item">• {renderInlineMarkdown(line.slice(2))}</p>);
      } else if (line.startsWith("> ")) {
        elements.push(<blockquote key={i} className="summary-md-quote">{line.slice(2)}</blockquote>);
      } else if (line.trim() === "") {
        elements.push(<br key={i} />);
      } else {
        elements.push(<p key={i} className="summary-md-p">{renderInlineMarkdown(line)}</p>);
      }
      i++;
    }
    return elements;
  };

  const renderInlineMarkdown = (text: string) => {
    // 渲染行内 **bold**
    const parts = text.split(/(\*\*[^*]+\*\*)/g);
    return parts.map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return <strong key={i}>{part.slice(2, -2)}</strong>;
      }
      return part;
    });
  };

  // ── 渲染 ──────────────────────────────────────────
  return (
    <div className="summary-layout">
      {/* 左侧会话列表 */}
      <aside className="summary-sidebar">
        <div className="summary-sidebar-header">
          <h3>智能总结</h3>
          <button className="summary-new-btn" onClick={openCreate}>+ 新建</button>
        </div>
        <div className="summary-list">
          {loading && sessions.length === 0 && (
            <div className="summary-empty">加载中...</div>
          )}
          {!loading && sessions.length === 0 && (
            <div className="summary-empty">
              <div className="summary-empty-icon">📝</div>
              <p>暂无总结</p>
              <p className="summary-empty-hint">点击「新建」创建你的第一个智能总结</p>
            </div>
          )}
          {sessions.map((s) => {
            const st = statusLabel(s.status);
            return (
              <div
                key={s.id}
                className={`summary-item ${s.id === activeSessionId ? "active" : ""}`}
                onClick={() => openSession(s)}
              >
                <div className="summary-item-title">{s.title}</div>
                <div className="summary-item-desc">{sourceDesc(s)}</div>
                <div className="summary-item-meta">
                  <span className={`summary-status-tag ${st.cls}`}>{st.text}</span>
                  <span className="summary-item-time">{formatTime(s.updated_at)}</span>
                </div>
              </div>
            );
          })}
        </div>
      </aside>

      {/* 右侧内容区 */}
      <main className="summary-main">
        {view === "list" && (
          <div className="summary-welcome">
            <div className="summary-welcome-icon">📝</div>
            <h2>智能总结</h2>
            <p>选择聊天记录，让 AI 帮你生成结构化的工作总结</p>
            <p className="summary-welcome-sub">支持群聊总结、私聊归纳、自由主题</p>
            <button className="summary-start-btn" onClick={openCreate}>开始新建总结</button>
          </div>
        )}

        {view === "detail" && activeSession && (
          <div className="summary-detail">
            {/* 顶部栏 */}
            <div className="summary-detail-header">
              <button className="summary-back-btn" onClick={backToList}>← 返回</button>
              <div className="summary-detail-title-area">
                <h2>{activeSession.title}</h2>
                <span className="summary-detail-source">{sourceDesc(activeSession)}</span>
              </div>
              <div className="summary-detail-actions">
                <button className="sum-btn-secondary" onClick={() => { /* 展开邀请 */ setShowInvite(true); }}>
                  👥 邀请
                </button>
                <button className="sum-btn-secondary" onClick={handleCopy}>📋 复制</button>
                <button className="sum-btn-primary" onClick={handleRegenerate} disabled={generating}>
                  {generating ? "⏳ 生成中..." : "🔄 重新生成"}
                </button>
              </div>
            </div>

            {/* 参与者 */}
            <div className="summary-participants">
              {activeSession.participants?.map((p) => (
                <span key={p.user_id} className="summary-participant-chip" title={p.nickname}>
                  <span className="summary-participant-avatar">
                    {p.nickname?.charAt(0) || "?"}
                  </span>
                  <span className="summary-participant-name">{p.nickname}</span>
                  {p.role === "creator" && <span className="summary-creator-tag">创建者</span>}
                </span>
              ))}
            </div>

            {/* 总结内容 */}
            <div className="summary-content-area">
              {/* 状态提示 */}
              {activeSession.status === "generating" && (
                <div className="summary-generating">
                  <span className="summary-spinner" />
                  <span>AI 正在生成总结...</span>
                </div>
              )}

              {activeSession.status === "failed" && (
                <div className="summary-failed-banner">
                  ⚠️ 总结生成失败，请点击「重新生成」重试
                </div>
              )}

              {activeSession.status === "pending" && activeSession.source_type !== "free" && (
                <div className="summary-pending-banner">
                  <p>总结尚未生成</p>
                  <button className="sum-btn-primary" onClick={handleRegenerate} disabled={generating}>
                    立即生成
                  </button>
                </div>
              )}

              {/* 总结正文 */}
              {(activeSession.status === "completed" || activeSession.status === "generating") && activeSession.summary_content && (
                <div className="summary-card">
                  <div className="summary-card-body">
                    {renderMarkdown(activeSession.summary_content)}
                  </div>
                  <div className="summary-card-footer">
                    生成时间：{formatTime(activeSession.updated_at)}
                  </div>
                </div>
              )}

              {activeSession.status === "completed" && !activeSession.summary_content && (
                <div className="summary-pending-banner">
                  <p>总结内容为空</p>
                  <button className="sum-btn-primary" onClick={handleRegenerate} disabled={generating}>
                    立即生成
                  </button>
                </div>
              )}
            </div>

            {/* 追问区域 */}
            <div className="summary-chat-section">
              <div className="summary-chat-header">
                <span>💬 继续询问本次总结的细节</span>
              </div>
              <div className="summary-chat-messages">
                {activeMsgs.length === 0 && (
                  <div className="summary-chat-hint">
                    你可以基于总结内容继续提问，比如「请详细说明待办事项的第一项」「有哪些关键风险需要关注」
                  </div>
                )}
                {activeMsgs.map((msg: SummaryMessage) => (
                  <div key={msg.id} className={`summary-chat-msg ${msg.role}`}>
                    <div className="summary-chat-msg-content">{msg.content}</div>
                  </div>
                ))}
                {chatBusy && (
                  <div className="summary-chat-msg assistant">
                    <div className="summary-chat-msg-content">
                      <span className="summary-thinking-dots"><span>.</span><span>.</span><span>.</span></span>
                    </div>
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>
              <div className="summary-chat-input-row">
                <textarea
                  ref={inputRef}
                  className="summary-chat-input"
                  placeholder="基于总结内容继续提问..."
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSendChat();
                    }
                  }}
                  rows={2}
                  disabled={chatBusy}
                />
                <button
                  className="sum-btn-primary"
                  onClick={handleSendChat}
                  disabled={chatBusy || !chatInput.trim()}
                >
                  发送
                </button>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* ── 新建总结弹窗 ────────────────────────────── */}
      {showCreate && (
        <div className="summary-modal-overlay" onClick={() => setShowCreate(false)}>
          <div className="summary-modal" onClick={(e) => e.stopPropagation()}>
            <div className="summary-modal-header">
              <h3>新建智能总结</h3>
              <button className="summary-modal-close" onClick={() => setShowCreate(false)}>✕</button>
            </div>

            {createStep === "type" && (
              <div className="summary-modal-body">
                <p className="summary-modal-label">选择总结类型</p>
                <div className="summary-type-options">
                  <div
                    className={`summary-type-card ${createForm.source_type === "conversation" ? "active" : ""}`}
                    onClick={() => setCreateForm((f) => ({ ...f, source_type: "conversation", source_ids: [], source_names: [] }))}
                  >
                    <span className="summary-type-icon">💬</span>
                    <div>
                      <div className="summary-type-title">指定聊天总结</div>
                      <div className="summary-type-desc">选择一个或多个私聊、群聊进行总结</div>
                    </div>
                  </div>
                  <div
                    className={`summary-type-card ${createForm.source_type === "group" ? "active" : ""}`}
                    onClick={() => setCreateForm((f) => ({ ...f, source_type: "group", source_ids: [], source_names: [] }))}
                  >
                    <span className="summary-type-icon">👥</span>
                    <div>
                      <div className="summary-type-title">群聊总结</div>
                      <div className="summary-type-desc">总结指定群聊的讨论内容</div>
                    </div>
                  </div>
                  <div
                    className={`summary-type-card ${createForm.source_type === "free" ? "active" : ""}`}
                    onClick={() => setCreateForm((f) => ({ ...f, source_type: "free", source_ids: [], source_names: [] }))}
                  >
                    <span className="summary-type-icon">✏️</span>
                    <div>
                      <div className="summary-type-title">自由主题</div>
                      <div className="summary-type-desc">输入你想总结的任何主题或内容</div>
                    </div>
                  </div>
                </div>

                {createForm.source_type !== "free" && (
                  <>
                    <p className="summary-modal-label" style={{ marginTop: 20 }}>选择聊天的来源</p>
                    <div className="summary-source-list">
                      {sourcesLoading && (
                        <p className="summary-empty-hint">
                          <span className="summary-spinner-sm" /> 加载中...
                        </p>
                      )}
                      {!sourcesLoading && sourcesError && (
                        <p className="summary-error-hint">⚠️ {sourcesError}</p>
                      )}
                      {!sourcesLoading && !sourcesError && sources.length === 0 && (
                        <p className="summary-empty-hint">
                          暂无可用聊天来源，请先在「消息」页面创建会话或加入群聊
                        </p>
                      )}
                      {!sourcesLoading && sources.filter((s) =>
                        createForm.source_type === "group" ? s.source_type === "group" : true
                      ).map((src) => (
                        <div
                          key={src.id}
                          className={`summary-source-chip ${selectedSourceIds.includes(src.id) ? "active" : ""}`}
                          onClick={() => toggleSource(src)}
                        >
                          <span className="summary-source-avatar">
                            {src.avatar ? <img src={src.avatar} alt="" /> : (src.name?.charAt(0) || "?")}
                          </span>
                          <span className="summary-source-name">{src.name}</span>
                          <span className="summary-source-type-tag">
                            {src.source_type === "group" ? "群聊" : "私聊"}
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                <div className="summary-modal-footer">
                  <button className="btn-secondary" onClick={() => setShowCreate(false)}>取消</button>
                  <button
                    className="sum-btn-primary"
                    onClick={() => {
                      if (createForm.source_type === "free") {
                        setCreateStep("config");
                      } else if (selectedSourceIds.length > 0) {
                        confirmSources();
                      }
                    }}
                    disabled={createForm.source_type !== "free" && selectedSourceIds.length === 0}
                  >
                    下一步
                  </button>
                </div>
              </div>
            )}

            {createStep === "config" && (
              <div className="summary-modal-body">
                <p className="summary-modal-label">总结标题</p>
                <input
                  className="summary-title-input"
                  placeholder="例如：本周产品迭代讨论总结"
                  value={createForm.title}
                  onChange={(e) => setCreateForm((f) => ({ ...f, title: e.target.value }))}
                  autoFocus
                />

                {createForm.source_ids.length > 0 && (
                  <>
                    <p className="summary-modal-label" style={{ marginTop: 16 }}>已选择的来源</p>
                    <div className="summary-selected-sources">
                      {createForm.source_names.map((name, i) => (
                        <span key={i} className="summary-selected-tag">{name}</span>
                      ))}
                    </div>
                  </>
                )}

                <p className="summary-modal-label" style={{ marginTop: 16 }}>
                  邀请同事（可选）
                  <button className="summary-invite-toggle" onClick={() => setShowInvite(!showInvite)}>
                    {showInvite ? "收起" : "展开"}
                  </button>
                </p>
                {showInvite && (
                  <div className="summary-invite-list">
                    {allUsers.length === 0 && <p className="summary-empty-hint">加载中...</p>}
                    {allUsers.map((u: any) => (
                      <div
                        key={u.id}
                        className={`summary-invite-chip ${selectedInviteIds.includes(u.id) ? "active" : ""}`}
                        onClick={() => toggleInvite(u.id)}
                      >
                        <span className="summary-invite-avatar">{u.nickname?.charAt(0) || "?"}</span>
                        <span>{u.nickname || u.email}</span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="summary-modal-footer">
                  <button className="btn-secondary" onClick={() => setCreateStep("type")}>上一步</button>
                  <button
                    className="sum-btn-primary"
                    onClick={handleCreate}
                    disabled={!createForm.title.trim()}
                  >
                    创建并生成总结
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ── 邀请弹窗 ─────────────────────────────────── */}
      {showInvite && view === "detail" && (
        <div className="summary-modal-overlay" onClick={() => setShowInvite(false)}>
          <div className="summary-modal summary-modal-sm" onClick={(e) => e.stopPropagation()}>
            <div className="summary-modal-header">
              <h3>邀请同事</h3>
              <button className="summary-modal-close" onClick={() => setShowInvite(false)}>✕</button>
            </div>
            <div className="summary-modal-body">
              <div className="summary-invite-list">
                {allUsers.length === 0 && (
                  <p className="summary-empty-hint" onClick={() => loadSourcesAndUsers()}>点击加载用户列表</p>
                )}
                {allUsers.filter((u: any) => !activeSession?.participants?.find((p) => p.user_id === u.id)).map((u: any) => (
                  <div
                    key={u.id}
                    className={`summary-invite-chip ${selectedInviteIds.includes(u.id) ? "active" : ""}`}
                    onClick={() => toggleInvite(u.id)}
                  >
                    <span className="summary-invite-avatar">{u.nickname?.charAt(0) || "?"}</span>
                    <span>{u.nickname || u.email}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="summary-modal-footer">
              <button className="btn-secondary" onClick={() => { setShowInvite(false); setSelectedInviteIds([]); }}>取消</button>
              <button
                className="sum-btn-primary"
                onClick={async () => {
                  if (activeSessionId && selectedInviteIds.length > 0) {
                    await inviteUsers(activeSessionId, selectedInviteIds);
                  }
                  setSelectedInviteIds([]);
                  setShowInvite(false);
                }}
                disabled={selectedInviteIds.length === 0}
              >
                邀请 ({selectedInviteIds.length})
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
