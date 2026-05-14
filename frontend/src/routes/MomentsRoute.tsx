import { useState, useEffect, useRef } from "react";
import { api } from "../api/client";
import { useAuthStore } from "../stores/authStore";
import { useAgentStore } from "../stores/agentStore";

interface Moment {
  id: string;
  author_id: string;
  author_name: string;
  author_avatar: string;
  content: string;
  media_urls: string[];
  tags: string[];
  like_count: number;
  comment_count: number;
  is_liked: number;
  source: string;
  created_at: string;
}

interface Comment {
  id: string;
  author_name: string;
  author_avatar: string;
  content: string;
  created_at: string;
}

export function MomentsRoute() {
  const { user } = useAuthStore();
  const { agents } = useAgentStore();
  const [moments, setMoments] = useState<Moment[]>([]);
  const [loading, setLoading] = useState(false);
  const [showPost, setShowPost] = useState(false);
  const [showAgentDraft, setShowAgentDraft] = useState(false);
  const [postContent, setPostContent] = useState("");
  const [draftPrompt, setDraftPrompt] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [expandedComments, setExpandedComments] = useState<Record<string, Comment[]>>({});
  const [commentInputs, setCommentInputs] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);

  const operationsAgents = agents.filter(
    (a) => a.status !== "deleted" && (a.description?.includes("运营") || a.name?.includes("运营"))
  );

  const fetchMoments = async () => {
    setLoading(true);
    try {
      const data = await api.get<Moment[]>("/moments");
      setMoments(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMoments();
  }, []);

  const handlePost = async () => {
    if (!postContent.trim()) return;
    setSubmitting(true);
    try {
      await api.post("/moments", { content: postContent, visibility: "all" });
      setPostContent("");
      setShowPost(false);
      await fetchMoments();
    } catch (e) {
      alert("发布失败");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLike = async (momentId: string) => {
    try {
      await api.post(`/moments/${momentId}/like`, {});
      setMoments((prev) =>
        prev.map((m) =>
          m.id === momentId
            ? { ...m, is_liked: m.is_liked ? 0 : 1, like_count: m.is_liked ? m.like_count - 1 : m.like_count + 1 }
            : m
        )
      );
    } catch {}
  };

  const fetchComments = async (momentId: string) => {
    if (expandedComments[momentId]) {
      setExpandedComments((prev) => { const n = { ...prev }; delete n[momentId]; return n; });
      return;
    }
    try {
      const data = await api.get<Comment[]>(`/moments/${momentId}/comments`);
      setExpandedComments((prev) => ({ ...prev, [momentId]: data }));
    } catch {}
  };

  const handleComment = async (momentId: string) => {
    const content = commentInputs[momentId]?.trim();
    if (!content) return;
    try {
      await api.post(`/moments/${momentId}/comments`, { content });
      setCommentInputs((prev) => ({ ...prev, [momentId]: "" }));
      await fetchComments(momentId);
      setMoments((prev) =>
        prev.map((m) => m.id === momentId ? { ...m, comment_count: m.comment_count + 1 } : m)
      );
    } catch {}
  };

  const handleAgentDraft = async () => {
    if (!selectedAgentId || !draftPrompt.trim()) return;
    setSubmitting(true);
    try {
      const result = await api.post<{ action_id: string }>("/moments/agent-draft", {
        agent_id: selectedAgentId,
        prompt: draftPrompt,
      });
      // 直接发布演示
      const published = await api.post<{ content: string }>(`/moments/agent-publish/${result.action_id}`, {});
      alert(`✅ 运营 Agent 已生成并发布：\n\n${published.content}`);
      setDraftPrompt("");
      setShowAgentDraft(false);
      await fetchMoments();
    } catch (e: any) {
      alert(`失败: ${e?.message || "未知错误"}`);
    } finally {
      setSubmitting(false);
    }
  };

  const formatTime = (ts: string) => {
    if (!ts) return "";
    const d = new Date(ts);
    const now = new Date();
    const diff = (now.getTime() - d.getTime()) / 1000;
    if (diff < 60) return "刚刚";
    if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`;
    return d.toLocaleDateString("zh-CN");
  };

  return (
    <div className="moments-route">
      {/* 顶部操作栏 */}
      <div className="moments-header">
        <h2>朋友圈</h2>
        <div className="moments-actions">
          <button className="btn-secondary" onClick={() => setShowAgentDraft(true)}>
            🤖 运营 Agent 生成
          </button>
          <button className="btn-primary" onClick={() => setShowPost(true)}>
            ✏️ 发朋友圈
          </button>
        </div>
      </div>

      {/* 发朋友圈弹窗 */}
      {showPost && (
        <div className="modal-overlay" onClick={() => setShowPost(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>发布朋友圈</h3>
            <textarea
              className="post-textarea"
              placeholder="这一刻的想法…"
              value={postContent}
              onChange={(e) => setPostContent(e.target.value)}
              rows={5}
              autoFocus
            />
            <div className="modal-footer">
              <button className="btn-secondary" onClick={() => setShowPost(false)}>取消</button>
              <button className="btn-primary" onClick={handlePost} disabled={submitting || !postContent.trim()}>
                {submitting ? "发布中…" : "发布"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Agent 草稿弹窗 */}
      {showAgentDraft && (
        <div className="modal-overlay" onClick={() => setShowAgentDraft(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>🤖 运营 Agent 生成文案</h3>
            <label>选择运营 Agent</label>
            <select
              className="form-select"
              value={selectedAgentId}
              onChange={(e) => setSelectedAgentId(e.target.value)}
            >
              <option value="">-- 选择 Agent --</option>
              {operationsAgents.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
              {agents.filter(a => a.status !== "deleted").map((a) => (
                operationsAgents.find(oa => oa.id === a.id) ? null :
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
            <label style={{ marginTop: "12px" }}>文案主题 / 要求</label>
            <textarea
              className="post-textarea"
              placeholder="例如：618 大促预热，主推护肤品，活泼风格"
              value={draftPrompt}
              onChange={(e) => setDraftPrompt(e.target.value)}
              rows={4}
            />
            <div className="modal-footer">
              <button className="btn-secondary" onClick={() => setShowAgentDraft(false)}>取消</button>
              <button
                className="btn-primary"
                onClick={handleAgentDraft}
                disabled={submitting || !selectedAgentId || !draftPrompt.trim()}
              >
                {submitting ? "生成中…" : "生成并发布"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 朋友圈列表 */}
      <div className="moments-feed">
        {loading && <div className="loading-tip">加载中…</div>}
        {!loading && moments.length === 0 && (
          <div className="empty-state">
            <div style={{ fontSize: "48px" }}>📸</div>
            <p>还没有朋友圈内容，来发布第一条吧！</p>
          </div>
        )}
        {moments.map((m) => (
          <div key={m.id} className={`moment-card ${m.source === "agent" ? "agent-moment" : ""}`}>
            <div className="moment-author">
              <div className="author-avatar">
                {m.author_avatar ? (
                  <img src={m.author_avatar} alt={m.author_name} />
                ) : (
                  <span>{(m.author_name || "?").charAt(0)}</span>
                )}
              </div>
              <div>
                <div className="author-name">
                  {m.author_name}
                  {m.source === "agent" && <span className="agent-tag">🤖 Agent</span>}
                </div>
                <div className="moment-time">{formatTime(m.created_at)}</div>
              </div>
            </div>
            <div className="moment-content">{m.content}</div>
            {m.tags && (Array.isArray(m.tags) ? m.tags : JSON.parse(m.tags || "[]")).length > 0 && (
              <div className="moment-tags">
                {(Array.isArray(m.tags) ? m.tags : JSON.parse(m.tags || "[]")).map((tag: string) => (
                  <span key={tag} className="tag">#{tag}</span>
                ))}
              </div>
            )}
            <div className="moment-actions">
              <button
                className={`action-btn ${m.is_liked ? "liked" : ""}`}
                onClick={() => handleLike(m.id)}
              >
                {m.is_liked ? "❤️" : "🤍"} {m.like_count}
              </button>
              <button className="action-btn" onClick={() => fetchComments(m.id)}>
                💬 {m.comment_count}
              </button>
            </div>
            {/* 评论区 */}
            {expandedComments[m.id] && (
              <div className="moment-comments">
                {expandedComments[m.id].map((c) => (
                  <div key={c.id} className="comment-item">
                    <span className="comment-author">{c.author_name}：</span>
                    <span className="comment-content">{c.content}</span>
                  </div>
                ))}
                <div className="comment-input-row">
                  <input
                    className="comment-input"
                    placeholder="写评论…"
                    value={commentInputs[m.id] || ""}
                    onChange={(e) => setCommentInputs((prev) => ({ ...prev, [m.id]: e.target.value }))}
                    onKeyDown={(e) => e.key === "Enter" && handleComment(m.id)}
                  />
                  <button className="btn-sm" onClick={() => handleComment(m.id)}>发送</button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
