import { useState, useEffect } from "react";
import { api } from "../api/client";
import { useAgentStore } from "../stores/agentStore";

interface Post {
  id: string;
  author_id: string;
  author_name: string;
  author_avatar: string;
  title: string;
  content: string;
  category: string;
  tags: string[];
  like_count: number;
  view_count: number;
  comment_count: number;
  source: string;
  created_at: string;
}

interface Lead {
  id: string;
  post_id: string;
  post_title: string;
  user_name: string;
  user_avatar: string;
  lead_score: number;
  status: string;
  notes: string;
  created_at: string;
}

const CATEGORIES = ["全部", "求购", "求职", "技术交流", "行业资讯", "闲聊"];

export function PlazaRoute() {
  const { agents } = useAgentStore();
  const [posts, setPosts] = useState<Post[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [activeTab, setActiveTab] = useState<"feed" | "leads">("feed");
  const [activeCategory, setActiveCategory] = useState("全部");
  const [loading, setLoading] = useState(false);
  const [showPost, setShowPost] = useState(false);
  const [postForm, setPostForm] = useState({ title: "", content: "", category: "闲聊" });
  const [scanForm, setScanForm] = useState({ agent_id: "", keywords: "" });
  const [scanning, setScanning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [leadNote, setLeadNote] = useState("");

  const salesAgents = agents.filter((a) => a.status !== "deleted");

  const fetchPosts = async (category?: string) => {
    setLoading(true);
    try {
      const cat = category && category !== "全部" ? `?category=${encodeURIComponent(category)}` : "";
      const data = await api.get<Post[]>(`/plaza/posts${cat}`);
      setPosts(data);
    } finally {
      setLoading(false);
    }
  };

  const fetchLeads = async (agentId: string) => {
    if (!agentId) return;
    try {
      const data = await api.get<Lead[]>(`/plaza/leads?agent_id=${agentId}`);
      setLeads(data);
    } catch {}
  };

  useEffect(() => {
    fetchPosts();
  }, []);

  useEffect(() => {
    if (scanForm.agent_id) fetchLeads(scanForm.agent_id);
  }, [scanForm.agent_id]);

  const handlePublish = async () => {
    if (!postForm.title.trim() || !postForm.content.trim()) return;
    setSubmitting(true);
    try {
      await api.post("/plaza/posts", postForm);
      setPostForm({ title: "", content: "", category: "闲聊" });
      setShowPost(false);
      await fetchPosts(activeCategory);
    } finally {
      setSubmitting(false);
    }
  };

  const handleScan = async () => {
    if (!scanForm.agent_id) { alert("请先选择销售 Agent"); return; }
    setScanning(true);
    try {
      const keywords = scanForm.keywords.split(/[,，\s]+/).filter(Boolean);
      const result = await api.post<{ leads_created: number; leads: Lead[] }>("/plaza/leads/scan", {
        agent_id: scanForm.agent_id,
        keywords,
        max_posts: 20,
      });
      alert(`✅ 线索扫描完成！发现 ${result.leads_created} 条新线索`);
      await fetchLeads(scanForm.agent_id);
    } finally {
      setScanning(false);
    }
  };

  const handleUpdateLead = async (leadId: string, status: string) => {
    try {
      await api.patch(`/plaza/leads/${leadId}`, { status, notes: leadNote });
      setSelectedLead(null);
      setLeadNote("");
      if (scanForm.agent_id) fetchLeads(scanForm.agent_id);
    } catch {}
  };

  const scoreColor = (score: number) => {
    if (score >= 80) return "#22c55e";
    if (score >= 50) return "#f59e0b";
    return "#94a3b8";
  };

  const formatTime = (ts: string) => {
    if (!ts) return "";
    const d = new Date(ts);
    return d.toLocaleDateString("zh-CN");
  };

  return (
    <div className="plaza-route">
      <div className="plaza-header">
        <h2>广场</h2>
        <div style={{ display: "flex", gap: "8px" }}>
          <button className="btn-secondary" onClick={() => setActiveTab(activeTab === "feed" ? "leads" : "feed")}>
            {activeTab === "feed" ? "🎯 线索管理" : "📋 信息流"}
          </button>
          <button className="btn-primary" onClick={() => setShowPost(true)}>✏️ 发帖</button>
        </div>
      </div>

      {/* 发帖弹窗 */}
      {showPost && (
        <div className="modal-overlay" onClick={() => setShowPost(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>发帖到广场</h3>
            <input
              className="form-input"
              placeholder="帖子标题"
              value={postForm.title}
              onChange={(e) => setPostForm({ ...postForm, title: e.target.value })}
            />
            <select
              className="form-select"
              value={postForm.category}
              onChange={(e) => setPostForm({ ...postForm, category: e.target.value })}
              style={{ marginTop: "8px" }}
            >
              {CATEGORIES.filter(c => c !== "全部").map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <textarea
              className="post-textarea"
              placeholder="帖子内容…"
              value={postForm.content}
              onChange={(e) => setPostForm({ ...postForm, content: e.target.value })}
              rows={5}
              style={{ marginTop: "8px" }}
            />
            <div className="modal-footer">
              <button className="btn-secondary" onClick={() => setShowPost(false)}>取消</button>
              <button className="btn-primary" onClick={handlePublish} disabled={submitting}>
                {submitting ? "发布中…" : "发布"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 线索详情弹窗 */}
      {selectedLead && (
        <div className="modal-overlay" onClick={() => setSelectedLead(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>线索详情</h3>
            <p><strong>来源帖子：</strong>{selectedLead.post_title}</p>
            <p><strong>用户：</strong>{selectedLead.user_name}</p>
            <p><strong>评分：</strong>
              <span style={{ color: scoreColor(selectedLead.lead_score), fontWeight: 700 }}>
                {selectedLead.lead_score}分
              </span>
            </p>
            <p><strong>当前状态：</strong>{selectedLead.status}</p>
            <label>备注</label>
            <textarea
              className="post-textarea"
              value={leadNote}
              onChange={(e) => setLeadNote(e.target.value)}
              placeholder="添加备注…"
              rows={3}
            />
            <div className="modal-footer" style={{ flexWrap: "wrap", gap: "8px" }}>
              {["contacted", "interested", "deal_won", "deal_lost"].map((s) => (
                <button key={s} className="btn-secondary" onClick={() => handleUpdateLead(selectedLead.id, s)}>
                  标记为「{s}」
                </button>
              ))}
              <button className="btn-primary" onClick={() => handleUpdateLead(selectedLead.id, selectedLead.status)}>
                保存备注
              </button>
            </div>
          </div>
        </div>
      )}

      {activeTab === "feed" ? (
        <>
          {/* 分类筛选 */}
          <div className="category-tabs">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                className={`cat-tab ${activeCategory === cat ? "active" : ""}`}
                onClick={() => { setActiveCategory(cat); fetchPosts(cat); }}
              >
                {cat}
              </button>
            ))}
          </div>

          {/* 帖子列表 */}
          <div className="plaza-feed">
            {loading && <div className="loading-tip">加载中…</div>}
            {!loading && posts.length === 0 && (
              <div className="empty-state">
                <div style={{ fontSize: "48px" }}>📋</div>
                <p>暂无帖子，来发第一帖吧！</p>
              </div>
            )}
            {posts.map((p) => (
              <div key={p.id} className="plaza-card">
                <div className="plaza-card-header">
                  <div className="author-info">
                    <div className="author-avatar-sm">
                      {p.author_avatar ? <img src={p.author_avatar} alt="" /> : <span>{(p.author_name || "?").charAt(0)}</span>}
                    </div>
                    <div>
                      <div className="author-name">{p.author_name}</div>
                      <div className="post-meta">{p.category} · {formatTime(p.created_at)}</div>
                    </div>
                  </div>
                  <span className="view-count">👁 {p.view_count}</span>
                </div>
                <div className="plaza-card-title">{p.title}</div>
                <div className="plaza-card-content">{p.content.slice(0, 200)}{p.content.length > 200 ? "…" : ""}</div>
                <div className="plaza-card-footer">
                  <span>❤️ {p.like_count}</span>
                  <span>💬 {p.comment_count}</span>
                </div>
              </div>
            ))}
          </div>
        </>
      ) : (
        /* 线索管理面板 */
        <div className="leads-panel">
          <div className="leads-toolbar">
            <select
              className="form-select"
              value={scanForm.agent_id}
              onChange={(e) => setScanForm({ ...scanForm, agent_id: e.target.value })}
            >
              <option value="">选择销售 Agent</option>
              {salesAgents.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
            <input
              className="form-input"
              placeholder="关键词（逗号分隔，如：求购,采购,需要）"
              value={scanForm.keywords}
              onChange={(e) => setScanForm({ ...scanForm, keywords: e.target.value })}
            />
            <button className="btn-primary" onClick={handleScan} disabled={scanning}>
              {scanning ? "扫描中…" : "🔍 扫描线索"}
            </button>
          </div>

          <div className="leads-list">
            {leads.length === 0 && (
              <div className="empty-state">
                <div style={{ fontSize: "48px" }}>🎯</div>
                <p>选择 Agent 并点击「扫描线索」来发现潜在客户</p>
              </div>
            )}
            {leads.map((lead) => (
              <div key={lead.id} className="lead-card" onClick={() => { setSelectedLead(lead); setLeadNote(lead.notes || ""); }}>
                <div className="lead-user">
                  <div className="author-avatar-sm">
                    {lead.user_avatar ? <img src={lead.user_avatar} alt="" /> : <span>{(lead.user_name || "?").charAt(0)}</span>}
                  </div>
                  <div>
                    <div className="lead-name">{lead.user_name}</div>
                    <div className="lead-post">{lead.post_title}</div>
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                  <div className="lead-score" style={{ background: scoreColor(lead.lead_score) }}>
                    {lead.lead_score}分
                  </div>
                  <span className={`lead-status status-${lead.status}`}>{lead.status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
