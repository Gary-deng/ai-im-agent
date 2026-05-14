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

interface GroupMember {
  user_id: string;
  role: string;
  joined_at: string;
  nickname: string;
  avatar_url: string;
  member_type: "user" | "agent";
  agent_desc?: string;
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

  // 群成员面板
  const [showMembers, setShowMembers] = useState(false);
  const [groupMembers, setGroupMembers] = useState<GroupMember[]>([]);
  const [loadingMembers, setLoadingMembers] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteAgentOpen, setInviteAgentOpen] = useState(false);

  // 群聊智能总结
  const [summaryModal, setSummaryModal] = useState<{ open: boolean; text: string; loading: boolean }>({
    open: false, text: "", loading: false,
  });

  const activeConv = conversations.find((c) => c.id === activeConvId);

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

      setConversations(mapped);
      if (!activeConvId && mapped.length > 0) {
        setActiveConv(mapped[0].id);
      }
    } catch (e) {
      await fetchAgents();
    } finally {
      setLoadingConvs(false);
    }
  };

  // 拉取群成员
  const fetchGroupMembers = async () => {
    if (!activeConv || activeConv.type !== "group" || !activeConv.group_id) {
      setShowMembers(false);
      return;
    }
    setLoadingMembers(true);
    try {
      const data = await api.get<any>(`/groups/${activeConv.group_id}`);
      setGroupMembers(data.members || []);
    } catch {
      setGroupMembers([]);
    } finally {
      setLoadingMembers(false);
    }
  };

  useEffect(() => {
    fetchAgents();
    fetchConversations();
  }, []);

  useEffect(() => {
    if (activeConv?.type === "group") {
      fetchGroupMembers();
    } else {
      setShowMembers(false);
    }
  }, [activeConvId]);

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

  const startAgentChat = async (agentId: string) => {
    try {
      const conv = await api.post<any>("/conversations/agent", { agent_id: agentId });
      await fetchConversations();
      setActiveConv(conv.id);
    } catch {}
  };

  const handleSend = (text: string) => {
    if (!activeConvId || !activeConv) return;
    sendMessage(text, activeConvId, {
      agentId: activeConv.agent_id,
      sessionId: activeConvId,
      groupId: activeConv.group_id,
    });
  };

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

  // 群成员操作
  const handleInviteMember = async (userId: string) => {
    if (!activeConv?.group_id) return;
    try {
      await api.post(`/groups/${activeConv.group_id}/members`, { user_ids: [userId] });
      fetchGroupMembers();
    } catch (e: any) {
      alert(e?.message || "邀请失败");
    }
  };

  const handleInviteAgent = async (agentId: string) => {
    if (!activeConv?.group_id) return;
    try {
      await api.post(`/groups/${activeConv.group_id}/members/agent`, { agent_id: agentId });
      fetchGroupMembers();
      setInviteAgentOpen(false);
    } catch (e: any) {
      alert(e?.message || "邀请 Agent 失败");
    }
  };

  const handleRemoveMember = async (memberId: string) => {
    if (!activeConv?.group_id) return;
    if (!confirm("确定要移除该成员吗？")) return;
    try {
      await api.delete(`/groups/${activeConv.group_id}/members/${memberId}`);
      fetchGroupMembers();
    } catch (e: any) {
      alert(e?.message || "移除失败");
    }
  };

  const fetchAllUsers = async () => {
    try {
      const users = await api.get<any[]>("/users");
      setAllUsers(users.filter((u) => u.id !== user?.id));
    } catch {}
  };

  const isOwner = activeConv?.type === "group" && groupMembers.some(
    (m) => m.user_id === user?.id && m.role === "owner"
  );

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
              <div className="chat-header-actions">
                {activeConv.type === "group" && (
                  <button
                    className={`btn-summary ${showMembers ? "active" : ""}`}
                    onClick={() => { setShowMembers((v) => !v); fetchGroupMembers(); }}
                    title="查看群成员"
                  >
                    👥 成员 ({groupMembers.length})
                  </button>
                )}
                <button className="btn-summary" onClick={handleSummary} title="AI 智能总结本对话">
                  📋 智能总结
                </button>
              </div>
            </div>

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

            {/* 群成员侧边栏 */}
            {activeConv.type === "group" && showMembers && (
              <div className="member-panel">
                <div className="member-panel-header">
                  <span>群成员 · {groupMembers.length} 人</span>
                  <button className="close-btn" onClick={() => setShowMembers(false)}>✕</button>
                </div>

                {loadingMembers ? (
                  <div className="member-panel-loading">加载中…</div>
                ) : (
                  <div className="member-list">
                    {groupMembers.map((m) => (
                      <div key={m.user_id} className="member-item">
                        <div className={`member-avatar ${m.member_type}`}>
                          {m.avatar_url ? (
                            <img src={m.avatar_url} alt="" />
                          ) : (
                            <span>{(m.nickname || "?").charAt(0)}</span>
                          )}
                        </div>
                        <div className="member-info">
                          <span className="member-name">
                            {m.nickname}
                            {m.member_type === "agent" && <span className="agent-tag">AI</span>}
                          </span>
                          <span className="member-role">
                            {m.role === "owner" ? "群主" : m.role === "agent" ? "AI 助手" : "成员"}
                          </span>
                        </div>
                        {isOwner && m.role !== "owner" && (
                          <button
                            className="member-action-btn"
                            onClick={() => handleRemoveMember(m.user_id)}
                            title="移除成员"
                          >
                            ✕
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {/* 群主操作区 */}
                {isOwner && (
                  <div className="member-panel-actions">
                    <button
                      className="btn-sm btn-primary"
                      onClick={() => { setInviteOpen(true); fetchAllUsers(); }}
                    >
                      + 邀请成员
                    </button>
                    <button
                      className="btn-sm"
                      onClick={() => setInviteAgentOpen(true)}
                      style={{ marginLeft: 6 }}
                    >
                      🤖 拉 Agent
                    </button>
                  </div>
                )}

                {/* 邀请成员弹出 */}
                {inviteOpen && (
                  <div className="member-invite-panel">
                    <div className="inline-panel-header">
                      <span>邀请成员入群</span>
                      <button className="close-btn" onClick={() => setInviteOpen(false)}>✕</button>
                    </div>
                    <div className="user-select-list" style={{ maxHeight: 200, overflowY: "auto" }}>
                      {allUsers
                        .filter((u) => !groupMembers.some((gm) => gm.user_id === u.id))
                        .map((u) => (
                          <div key={u.id} className="user-select-item" onClick={() => handleInviteMember(u.id)}>
                            <div className="author-avatar-sm">
                              {u.avatar_url ? <img src={u.avatar_url} alt="" /> : <span>{(u.nickname || "?").charAt(0)}</span>}
                            </div>
                            <span>{u.nickname}</span>
                            <span style={{ marginLeft: "auto", color: "#667eea", fontSize: 12 }}>邀请</span>
                          </div>
                        ))}
                      {allUsers.filter((u) => !groupMembers.some((gm) => gm.user_id === u.id)).length === 0 && (
                        <p style={{ padding: 12, color: "#888", fontSize: 13 }}>没有可邀请的用户</p>
                      )}
                    </div>
                  </div>
                )}

                {/* 邀请 Agent 弹出 */}
                {inviteAgentOpen && (
                  <div className="member-invite-panel">
                    <div className="inline-panel-header">
                      <span>拉 Agent 入群（可 @召唤）</span>
                      <button className="close-btn" onClick={() => setInviteAgentOpen(false)}>✕</button>
                    </div>
                    <div className="user-select-list" style={{ maxHeight: 200, overflowY: "auto" }}>
                      {agents
                        .filter((a) => a.status !== "deleted" && !groupMembers.some((gm) => gm.user_id === a.id))
                        .map((a) => (
                          <div key={a.id} className="user-select-item" onClick={() => handleInviteAgent(a.id)}>
                            <div className="author-avatar-sm">
                              {a.avatar_url ? <img src={a.avatar_url} alt="" /> : <span>{(a.name || "?").charAt(0)}</span>}
                            </div>
                            <span>{a.name}</span>
                            <span style={{ marginLeft: "auto", color: "#7c3aed", fontSize: 12 }}>🤖 邀请</span>
                          </div>
                        ))}
                      {agents.filter((a) => a.status !== "deleted" && !groupMembers.some((gm) => gm.user_id === a.id)).length === 0 && (
                        <p style={{ padding: 12, color: "#888", fontSize: 13 }}>所有 Agent 已在群内</p>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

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
