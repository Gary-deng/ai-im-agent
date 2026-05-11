import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAgentStore } from "../stores/agentStore";
import { useChatStore } from "../stores/chatStore";
import { useAuthStore } from "../stores/authStore";

interface User {
  id: string;
  email: string;
  nickname: string;
  avatar_url: string;
}

interface Group {
  id: string;
  name: string;
  avatar_url: string;
  description: string;
  member_count: number;
  bound_agent_id?: string;
  conversation_id?: string;
}

export function ContactsRoute() {
  const navigate = useNavigate();
  const { agents, fetchAgents } = useAgentStore();
  const { setActiveConv } = useChatStore();
  const { user } = useAuthStore();
  const [users, setUsers] = useState<User[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  const [tab, setTab] = useState<"agents" | "users" | "groups">("agents");
  const [showCreateGroup, setShowCreateGroup] = useState(false);
  const [groupForm, setGroupForm] = useState({ name: "", description: "", bound_agent_id: "", member_ids: [] as string[] });
  const [profileEdit, setProfileEdit] = useState(false);
  const [profileForm, setProfileForm] = useState({ nickname: "", bio: "" });
  const [myProfile, setMyProfile] = useState<any>(null);

  useEffect(() => {
    fetchAgents();
    api.get<User[]>("/users").then(setUsers).catch(() => {});
    api.get<Group[]>("/groups").then(setGroups).catch(() => {});
    api.get<any>("/profile").then((p) => { setMyProfile(p); setProfileForm({ nickname: p.nickname || "", bio: p.bio || "" }); }).catch(() => {});
  }, []);

  const chatWithAgent = async (agentId: string) => {
    try {
      const conv = await api.post<any>("/conversations/agent", { agent_id: agentId });
      setActiveConv(conv.id);
      navigate("/chat");
    } catch {}
  };

  const chatWithUser = async (userId: string) => {
    try {
      const conv = await api.post<any>("/conversations/private", { peer_user_id: userId });
      setActiveConv(conv.id);
      navigate("/chat");
    } catch (e: any) {
      alert(e.message || "创建私聊失败");
    }
  };

  const chatWithGroup = (convId: string) => {
    if (convId) {
      setActiveConv(convId);
      navigate("/chat");
    }
  };

  const handleCreateGroup = async () => {
    if (!groupForm.name.trim()) return;
    try {
      const result = await api.post<any>("/groups", {
        name: groupForm.name,
        description: groupForm.description,
        bound_agent_id: groupForm.bound_agent_id || undefined,
      });
      setGroups((prev) => [result, ...prev]);
      setShowCreateGroup(false);
      setGroupForm({ name: "", description: "", bound_agent_id: "", member_ids: [] });
    } catch (e: any) {
      alert(e.message || "创建群组失败");
    }
  };

  const handleSaveProfile = async () => {
    try {
      await api.patch("/profile", profileForm);
      setMyProfile((p: any) => ({ ...p, ...profileForm }));
      setProfileEdit(false);
    } catch {}
  };

  return (
    <div className="contacts-route">
      <div className="contacts-header">
        <h2>联系人</h2>
        <div className="contacts-tabs">
          {(["agents", "users", "groups"] as const).map((t) => (
            <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
              {{ agents: "AI 助手", users: "用户", groups: "群组" }[t]}
            </button>
          ))}
        </div>
      </div>

      {/* 我的资料卡 */}
      {myProfile && (
        <div className="my-profile-card">
          <div className="contact-avatar">
            {myProfile.avatar_url ? <img src={myProfile.avatar_url} alt="" /> : <span>{(myProfile.nickname || "?").charAt(0)}</span>}
          </div>
          <div className="contact-info" style={{ flex: 1 }}>
            {profileEdit ? (
              <>
                <input className="form-input-sm" value={profileForm.nickname} onChange={(e) => setProfileForm({ ...profileForm, nickname: e.target.value })} placeholder="昵称" />
                <input className="form-input-sm" value={profileForm.bio} onChange={(e) => setProfileForm({ ...profileForm, bio: e.target.value })} placeholder="个人简介" />
                <div style={{ marginTop: "6px", display: "flex", gap: "6px" }}>
                  <button className="btn-sm btn-primary" onClick={handleSaveProfile}>保存</button>
                  <button className="btn-sm" onClick={() => setProfileEdit(false)}>取消</button>
                </div>
              </>
            ) : (
              <>
                <span className="contact-name">{myProfile.nickname}</span>
                <span className="contact-sub">{myProfile.bio || myProfile.email}</span>
              </>
            )}
          </div>
          {!profileEdit && <button className="btn-sm" onClick={() => setProfileEdit(true)}>编辑</button>}
        </div>
      )}

      {/* AI 助手列表 */}
      {tab === "agents" && (
        <div className="contact-list">
          {agents.filter((a) => a.status !== "deleted").map((agent) => (
            <div key={agent.id} className="contact-item" onClick={() => chatWithAgent(agent.id)}>
              <div className="contact-avatar">
                {agent.avatar_url ? <img src={agent.avatar_url} alt={agent.name} /> : <span>{agent.name.charAt(0)}</span>}
                <span className={`status-dot ${agent.status === "active" ? "active" : "paused"}`} />
              </div>
              <div className="contact-info">
                <span className="contact-name">{agent.name}</span>
                <span className="contact-sub">
                  {agent.status === "active" ? "服务中" : "已停用"} · {agent.description?.slice(0, 30) || "AI 助手"}
                </span>
              </div>
              <span className="agent-badge-sm">智</span>
            </div>
          ))}
          {agents.filter((a) => a.status !== "deleted").length === 0 && (
            <div className="contact-empty"><p>还没有 AI 助手，前往 Agent 中心创建</p></div>
          )}
        </div>
      )}

      {/* 用户列表 */}
      {tab === "users" && (
        <div className="contact-list">
          {users.filter((u) => u.id !== user?.id).map((u) => (
            <div key={u.id} className="contact-item" onClick={() => chatWithUser(u.id)}>
              <div className="contact-avatar">
                {u.avatar_url ? <img src={u.avatar_url} alt={u.nickname} /> : <span>{(u.nickname || "?").charAt(0)}</span>}
                <span className="status-dot active" />
              </div>
              <div className="contact-info">
                <span className="contact-name">{u.nickname}</span>
                <span className="contact-sub">{u.email}</span>
              </div>
              <button className="btn-sm" onClick={(e) => { e.stopPropagation(); chatWithUser(u.id); }}>私聊</button>
            </div>
          ))}
          {users.filter((u) => u.id !== user?.id).length === 0 && (
            <p className="contact-empty">暂无其他用户</p>
          )}
        </div>
      )}

      {/* 群组列表 */}
      {tab === "groups" && (
        <div className="contact-list">
          <div style={{ padding: "8px 16px" }}>
            <button className="btn-primary" onClick={() => setShowCreateGroup(true)}>+ 新建群组</button>
          </div>

          {showCreateGroup && (
            <div className="inline-panel" style={{ margin: "0 16px 12px" }}>
              <div className="inline-panel-header">
                <span>新建群组</span>
                <button className="close-btn" onClick={() => setShowCreateGroup(false)}>✕</button>
              </div>
              <input className="form-input" placeholder="群组名称" value={groupForm.name}
                onChange={(e) => setGroupForm({ ...groupForm, name: e.target.value })} />
              <input className="form-input" placeholder="群组描述" value={groupForm.description}
                onChange={(e) => setGroupForm({ ...groupForm, description: e.target.value })} style={{ marginTop: "8px" }} />
              <select className="form-select" value={groupForm.bound_agent_id}
                onChange={(e) => setGroupForm({ ...groupForm, bound_agent_id: e.target.value })} style={{ marginTop: "8px" }}>
                <option value="">不绑定 Agent（可选）</option>
                {agents.filter((a) => a.status !== "deleted").map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
              <button className="btn-primary" style={{ marginTop: "8px" }} onClick={handleCreateGroup}>创建</button>
            </div>
          )}

          {groups.map((g) => (
            <div key={g.id} className="contact-item" onClick={() => g.conversation_id && chatWithGroup(g.conversation_id)}>
              <div className="contact-avatar">
                {g.avatar_url ? <img src={g.avatar_url} alt={g.name} /> : <span>{g.name.charAt(0)}</span>}
              </div>
              <div className="contact-info">
                <span className="contact-name">{g.name}</span>
                <span className="contact-sub">
                  {g.member_count} 人
                  {g.bound_agent_id && " · 🤖 已绑 Agent"}
                  {g.description && ` · ${g.description.slice(0, 20)}`}
                </span>
              </div>
              <button className="btn-sm" onClick={(e) => { e.stopPropagation(); g.conversation_id && chatWithGroup(g.conversation_id); }}>进入</button>
            </div>
          ))}
          {groups.length === 0 && (
            <div className="contact-empty"><p>还没有群组，点击「新建群组」创建</p></div>
          )}
        </div>
      )}
    </div>
  );
}
