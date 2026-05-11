import { useState, useEffect, useRef } from "react";
import { MessageThread } from "../components/chat/MessageThread";
import { InputArea } from "../components/chat/InputArea";
import { PendingActionCard } from "../components/chat/PendingActionCard";
import { useChatSocket } from "../hooks/useChatSocket";
import { useChatStore } from "../stores/chatStore";
import { useAgentStore } from "../stores/agentStore";
import { useAuthStore } from "../stores/authStore";
import { api } from "../api/client";

interface Conversation {
  id: string;
  type: "private" | "agent" | "group";
  name: string;
  avatar?: string;
  agent_id?: string;
  group_id?: string;
  peer_user_id?: string;
  last_msg?: string;
  last_msg_at?: string;
  unread_count?: number;
}

interface PendingAction {
  id: string;
  action_type: string;
  payload: Record<string, any>;
  expires_at: string;
  status: string;
}

export function ChatRoute() {
  const { sendMessage, sendFeedback } = useChatSocket();
  const { activeConvId, setActiveConv, route } = useChatStore();
  const { agents, fetchAgents } = useAgentStore();
  const { user } = useAuthStore();

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [pendingActions, setPendingActions] = useState<Record<string, PendingAction[]>>({});
  const [showNewPrivate, setShowNewPrivate] = useState(false);
  const [allUsers, setAllUsers] = useState<any[]>([]);
  const [loadingConvs, setLoadingConvs] = useState(false);
  // 群聊智能总结
  const [summaryModal, setSummaryModal] = useState<{ open: boolean; text: string; loading: boolean }>({
    open: false, text: "", loading: false,
  });

  const activeConv = conversations.find((c) => c.id === activeConvId);

  // 获取完整会话列表（包含私聊、群聊、Agent DM）
  const fetchConversations = async () => {
    setLoadingConvs(true);
    try {
      const rawConvs = await api.get<any[]>("/conversations");
      const mapped: Conversation[] = rawConvs.map((c) => {
        let name = "";
        let avatar = "";
        let agentId: string | undefined;
        let groupId: string | undefined;
        let peerUserId: string | undefined;

        if (c.type === "agent" && c.agent_info) {
          name = c.agent_info.name || "AI 助手";
          avatar = c.agent_info.avatar_url;
          agentId = c.agent_id;
        } else if (c.type === "private" && c.peer_user) {
          name = c.peer_user.nickname || "用户";
          avatar = c.peer_user.avatar_url;
          peerUserId = c.peer_user_id;
        } else if (c.type === "group" && c.group_info) {
          name = c.group_info.name || "群聊";
          avatar = c.group_info.avatar_url;
          groupId = c.group_id;
        } else {
          name = c.agent_id ? "AI 助手" : c.peer_user_id ? "用户" : "群聊";
        }

        return {
          id: c.id,
          type: c.type,
          name,
          avatar,
          agent_id: agentId || c.agent_id,
          group_id: groupId || c.group_id,
          peer_user_id: peerUserId || c.peer_user_id,
          last_msg: c.last_msg,
          last_msg_at: c.last_msg_at,
          unread_count: c.unread_count || 0,
        };
      });

      // 同时合并 Agent DM（从本地 agents store 中补充未建会话的 Agent）
      setConversations(mapped);
      if (!activeConvId && mapped.length > 0) {
        setActiveConv(mapped[0].id);
      }
    } catch (e) {
      // 降级：仅从 agents 列表构建 Agent DM
      await fetchAgents();
    } finally {
      setLoadingConvs(false);
    }
  };

  useEffect(() => {
    fetchAgents();
    fetchConversations();
  }, []);

  // 拉取待确认任务
  useEffect(() => {
    agents.filter((a) => a.status !== "deleted").forEach(async (agent) => {
      try {
        const actions = await api.get<PendingAction[]>(`/agents/${agent.id}/pending-actions`);
        if (actions.length > 0) {
          setPendingActions((prev) => ({ ...prev, [agent.id]: actions }));
        }
      } catch {}
    });
  }, [agents.length]);

  // 快速开启与 Agent 的对话
  const startAgentChat = async (agentId: string) => {
    try {
      const conv = await api.post<any>("/conversations/agent", { agent_id: agentId });
      await fetchConversations();
      setActiveConv(conv.id);
    } catch {}
  };

  // 发送消息
  const handleSend = (text: string) => {
    if (!activeConvId || !activeConv) return;
    sendMessage(text, activeConvId, {
      agentId: activeConv.agent_id,
      sessionId: activeConvId,
      groupId: activeConv.group_id,
    });
  };

  // 智能总结（群聊 + 私聊 + Agent DM）
  const handleSummary = async () => {
    if (!activeConv) return;
    setSummaryModal({ open: true, text: "", loading: true });
    try {
      let res: { summary: string };
      if (activeConv.type === "group" && activeConv.group_id) {
        res = await api.post<{ summary: string }>(`/groups/${activeConv.group_id}/summarize`);
      } else {
        res = await api.post<{ summary: string }>(`/conversations/${activeConv.id}/summarize`);
      }
      setSummaryModal({ open: true, text: res.summary, loading: false });
    } catch (e: any) {
      setSummaryModal({ open: true, text: `总结失败：${e?.message || "未知错误"}`, loading: false });
    }
  };

  // 开启私聊
  const handleStartPrivate = async (peerId: string) => {
    try {
      const conv = await api.post<any>("/conversations/private", { peer_user_id: peerId });
      await fetchConversations();
      setActiveConv(conv.id);
      setShowNewPrivate(false);
    } catch (e: any) {
      alert(e?.message || "创建私聊失败");
    }
  };

  const fetchAllUsers = async () => {
    try {
      const users = await api.get<any[]>("/users");
      setAllUsers(users.filter((u) => u.id !== user?.id));
    } catch {}
  };

  const typeIcon = (type: string) => {
    if (type === "agent") return "🤖";
    if (type === "group") return "👥";
    return "👤";
  };

  const formatTime = (ts: string) => {
    if (!ts) return "";
    const d = new Date(ts);
    const now = new Date();
    const diff = (now.getTime() - d.getTime()) / 1000;
    if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`;
    if (diff < 86400) return d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
    return d.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });
  };

  return (
    <div className="chat-layout">
      {/* 侧边栏：会话列表 */}
      <div className="conv-sidebar">
        <div className="sidebar-header">
          <h3>消息</h3>
          <div style={{ display: "flex", gap: "6px" }}>
            <button
              className="icon-btn"
              title="新建私聊"
              onClick={() => { setShowNewPrivate(true); fetchAllUsers(); }}
            >
              ✉️
            </button>
          </div>
        </div>

        {/* 新建私聊弹出 */}
        {showNewPrivate && (
          <div className="inline-panel">
            <div className="inline-panel-header">
              <span>选择用户私聊</span>
              <button className="close-btn" onClick={() => setShowNewPrivate(false)}>✕</button>
            </div>
            {allUsers.map((u) => (
              <div key={u.id} className="user-select-item" onClick={() => handleStartPrivate(u.id)}>
                <div className="author-avatar-sm">
                  {u.avatar_url ? <img src={u.avatar_url} alt="" /> : <span>{(u.nickname || "?").charAt(0)}</span>}
                </div>
                <span>{u.nickname}</span>
              </div>
            ))}
            {allUsers.length === 0 && <p style={{ padding: "12px", color: "#888", fontSize: "13px" }}>暂无其他用户</p>}
          </div>
        )}

        <div className="conv-list">
          {loadingConvs && <div className="loading-tip" style={{ padding: "16px" }}>加载中…</div>}
          {!loadingConvs && conversations.length === 0 && (
            <div className="conv-empty">
              <p>前往「Agent」创建你的第一个 AI 助手</p>
            </div>
          )}
          {conversations.map((conv) => (
            <div
              key={conv.id}
              className={`conv-item ${conv.id === activeConvId ? "active" : ""}`}
              onClick={() => setActiveConv(conv.id)}
            >
              <div className="conv-avatar">
                {conv.avatar ? (
                  <img src={conv.avatar} alt={conv.name} />
                ) : (
                  <span>{conv.name.charAt(0)}</span>
                )}
                <span className="type-badge">{typeIcon(conv.type)}</span>
              </div>
              <div className="conv-info">
                <div className="conv-name-row">
                  <span className="conv-name">{conv.name}</span>
                  {conv.last_msg_at && <span className="conv-time">{formatTime(conv.last_msg_at)}</span>}
                </div>
                <div className="conv-preview-row">
                  <span className="conv-preview">{conv.last_msg?.slice(0, 30) || (conv.type === "agent" ? "AI 助手" : conv.type === "group" ? "群聊" : "私聊")}</span>
                  {(conv.unread_count || 0) > 0 && (
                    <span className="unread-badge">{conv.unread_count}</span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* 快速访问 Agent DM */}
        {agents.filter((a) => a.status !== "deleted").some(
          (a) => !conversations.find((c) => c.agent_id === a.id)
        ) && (
          <div className="sidebar-section">
            <div className="sidebar-section-title">快速开始与 Agent 对话</div>
            {agents.filter((a) => a.status !== "deleted" && !conversations.find((c) => c.agent_id === a.id)).map((a) => (
              <div key={a.id} className="quick-agent-item" onClick={() => startAgentChat(a.id)}>
                <span>🤖</span>
                <span>{a.name}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 主聊天区 */}
      <div className="chat-main">
        {activeConv ? (
          <>
            <div className="chat-header">
              <div className="chat-header-left">
                <div className="header-avatar">
                  {activeConv.avatar ? (
                    <img src={activeConv.avatar} alt="" />
                  ) : (
                    <span>{activeConv.name.charAt(0)}</span>
                  )}
                </div>
                <div>
                  <div className="header-name">{activeConv.name}</div>
                  <div className="header-sub">
                    {activeConv.type === "agent" ? "AI 智能助手" : activeConv.type === "group" ? "群聊" : "私聊"}
                    {route && <span className="route-badge ml-2">{route}</span>}
                  </div>
                </div>
              </div>
              {/* 智能总结按钮（群聊、私聊、Agent DM 均可用）*/}
              <div className="chat-header-actions">
                <button className="btn-summary" onClick={handleSummary} title="AI 智能总结本对话">
                  📋 智能总结
                </button>
              </div>
            </div>

            {/* 待确认任务卡片（Agent DM）*/}
            {activeConv.agent_id && pendingActions[activeConv.agent_id]?.map((action) => (
              <PendingActionCard
                key={action.id}
                agentId={activeConv.agent_id!}
                action={action}
                onReviewed={(_result?: string) => {
                  setPendingActions((prev) => ({
                    ...prev,
                    [activeConv.agent_id!]: (prev[activeConv.agent_id!] || []).filter(
                      (a) => a.id !== action.id
                    ),
                  }));
                }}
              />
            ))}

            <MessageThread
              convId={activeConvId!}
              agentId={activeConv.agent_id}
              isGroup={activeConv.type === "group"}
              onFeedback={sendFeedback}
              onSend={handleSend}
            />
            <InputArea
              onSend={handleSend}
              placeholder={
                activeConv.type === "group"
                  ? `发送消息到群聊（@${activeConv.name} 触发 AI）`
                  : activeConv.type === "agent"
                  ? "和 AI 助手对话…"
                  : "发消息…"
              }
              showVoice
            />
          </>
        ) : (
          <div className="chat-empty">
            <div className="empty-icon">💬</div>
            <h3>选择一个会话开始对话</h3>
            <p>或前往「Agent」创建你的第一个智能助手</p>
          </div>
        )}
      </div>

      {/* 智能总结弹窗 */}
      {summaryModal.open && (
        <div className="modal-overlay" onClick={() => setSummaryModal({ open: false, text: "", loading: false })}>
          <div className="modal-box summary-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>📋 智能总结 · {activeConv?.name}</h3>
              <button className="modal-close" onClick={() => setSummaryModal({ open: false, text: "", loading: false })}>✕</button>
            </div>
            <div className="modal-body">
              {summaryModal.loading ? (
                <div className="summary-loading">
                  <div className="loading-spinner" />
                  <p>正在分析群聊内容，请稍候…</p>
                </div>
              ) : (
                <pre className="summary-content">{summaryModal.text}</pre>
              )}
            </div>
            {!summaryModal.loading && (
              <div className="modal-footer">
                <button
                  className="btn-primary"
                  onClick={() => setSummaryModal({ open: false, text: "", loading: false })}
                >
                  关闭
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
