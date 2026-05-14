import { useState, useEffect, useRef } from "react";
import { api } from "../../api/client";

interface KbDoc {
  id: string;
  filename: string;
  file_type: string;
  status: string;
  chunk_count?: number;
  error_msg?: string;
  created_at: string;
}

interface KnowledgeBase {
  id: string;
  name: string;
  description: string;
}

interface Props {
  onKbSelected?: (kbIds: string[]) => void;
  selectedKbIds?: string[];
}

const STATUS_META: Record<string, { icon: string; label: string; color: string }> = {
  pending:    { icon: "⏳", label: "等待中",  color: "#f59e0b" },
  parsing:    { icon: "📄", label: "解析中",  color: "#3b82f6" },
  chunking:   { icon: "✂️", label: "分块中",  color: "#8b5cf6" },
  embedding:  { icon: "🧮", label: "向量化",  color: "#ec4899" },
  ready:      { icon: "✅", label: "就绪",    color: "#22c55e" },
  failed:     { icon: "❌", label: "失败",    color: "#ef4444" },
};

export function KbUploader({ onKbSelected, selectedKbIds = [] }: Props) {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [activeKbId, setActiveKbId] = useState<string>("");
  const [docs, setDocs] = useState<KbDoc[]>([]);
  const [newKbName, setNewKbName] = useState("");
  const [uploading, setUploading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    fetchKbs();
  }, []);

  useEffect(() => {
    if (activeKbId) {
      fetchDocs();
      const id = setInterval(fetchDocs, 5000);
      pollRef.current = id;
      return () => clearInterval(id);
    }
    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [activeKbId]);

  const fetchKbs = async () => {
    try {
      const list = await api.get<KnowledgeBase[]>("/kb");
      setKbs(list);
      if (list.length > 0 && !activeKbId) setActiveKbId(list[0].id);
    } catch {}
  };

  const fetchDocs = async () => {
    if (!activeKbId) return;
    try {
      const list = await api.get<KbDoc[]>(`/kb/${activeKbId}/documents`);
      setDocs(list);
    } catch {}
  };

  const createKb = async () => {
    if (!newKbName.trim()) return;
    setCreating(true);
    setError("");
    try {
      const kb = await api.post<KnowledgeBase>("/kb", { name: newKbName });
      setKbs((k) => [kb, ...k]);
      setActiveKbId(kb.id);
      setNewKbName("");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setCreating(false);
    }
  };

  const uploadFile = async (file: File) => {
    if (!activeKbId) { setError("请先选择或创建知识库"); return; }
    setUploading(true);
    setError("");
    try {
      await api.upload(`/kb/${activeKbId}/documents`, file);
      await fetchDocs();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  };

  const activeKb = kbs.find((k) => k.id === activeKbId);
  const readyCount = docs.filter((d) => d.status === "ready").length;
  const processingCount = docs.filter((d) => !["ready", "failed"].includes(d.status)).length;

  return (
    <div className="kb-uploader-v2">
      {/* 头部 */}
      <div className="kb-header">
        <div>
          <h3 className="kb-title">📚 知识库管理</h3>
          <p className="kb-subtitle">上传文档构建知识库，Agent 将基于知识库内容进行回答</p>
        </div>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="kb-error" onClick={() => setError("")}>
          ⚠️ {error}
          <span className="kb-error-dismiss">×</span>
        </div>
      )}

      {/* 知识库列表 —— 卡片式 */}
      <div className="kb-list">
        {kbs.length === 0 && (
          <div className="kb-empty-hint">
            <span className="kb-empty-icon">📭</span>
            <p>还没有知识库，在下方创建一个吧</p>
          </div>
        )}
        {kbs.map((kb) => {
          const isActive = activeKbId === kb.id;
          const isSelected = selectedKbIds.includes(kb.id);
          return (
            <div
              key={kb.id}
              className={`kb-card ${isActive ? "active" : ""} ${isSelected ? "selected" : ""}`}
              onClick={() => setActiveKbId(kb.id)}
            >
              <div className="kb-card-left">
                <span className="kb-card-icon">{isActive ? "📖" : "📕"}</span>
                <div className="kb-card-info">
                  <span className="kb-card-name">{kb.name}</span>
                  {kb.description && (
                    <span className="kb-card-desc">{kb.description}</span>
                  )}
                </div>
              </div>
              {onKbSelected && (
                <label className="kb-card-check" onClick={(e) => e.stopPropagation()}>
                  <input
                    type="checkbox"
                    checked={isSelected}
                    onChange={(e) => {
                      const next = e.target.checked
                        ? [...selectedKbIds, kb.id]
                        : selectedKbIds.filter((id) => id !== kb.id);
                      onKbSelected(next);
                    }}
                  />
                  <span className="kb-check-label">{isSelected ? "已绑定" : "绑定"}</span>
                </label>
              )}
            </div>
          );
        })}
      </div>

      {/* 创建知识库 */}
      <div className="kb-create-card">
        <span className="kb-create-icon">➕</span>
        <input
          type="text"
          className="kb-create-input"
          placeholder="输入知识库名称，按 Enter 创建…"
          value={newKbName}
          onChange={(e) => setNewKbName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && createKb()}
        />
        <button
          className="kb-create-btn"
          onClick={createKb}
          disabled={creating || !newKbName.trim()}
        >
          {creating ? "创建中…" : "新建"}
        </button>
      </div>

      {/* 文档区域 */}
      {activeKb && (
        <div className="kb-docs-section">
          <div className="kb-docs-header">
            <h4>
              📁 {activeKb.name} 的文档
            </h4>
            <span className="kb-docs-stats">
              {readyCount > 0 && (
                <span className="stat-ready">{readyCount} 就绪</span>
              )}
              {processingCount > 0 && (
                <span className="stat-processing">{processingCount} 处理中</span>
              )}
              {docs.length === 0 && (
                <span className="stat-empty">空</span>
              )}
            </span>
          </div>

          {/* 文档列表 */}
          <div className="kb-docs-list">
            {docs.length === 0 && (
              <div className="kb-docs-empty">
                <span className="kb-docs-empty-icon">📂</span>
                <p>暂无文档</p>
                <p className="kb-docs-empty-hint">支持 PDF / TXT / MD / DOCX 格式</p>
              </div>
            )}
            {docs.map((doc) => {
              const meta = STATUS_META[doc.status] || STATUS_META.pending;
              return (
                <div key={doc.id} className="kb-doc-item">
                  <span className="kb-doc-icon">{meta.icon}</span>
                  <div className="kb-doc-info">
                    <span className="kb-doc-name" title={doc.filename}>
                      {doc.filename}
                    </span>
                    <span className="kb-doc-type">{doc.file_type?.toUpperCase()}</span>
                  </div>
                  <div className="kb-doc-meta">
                    <span
                      className="kb-doc-status"
                      style={{ color: meta.color, borderColor: meta.color }}
                    >
                      {doc.status === "ready"
                        ? `${doc.chunk_count || 0} 块`
                        : meta.label}
                    </span>
                    {doc.error_msg && (
                      <span className="kb-doc-error" title={doc.error_msg}>
                        ⚠️
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* 上传区域 */}
          <div
            className={`kb-upload-zone ${uploading ? "uploading" : ""}`}
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files[0];
              if (f) uploadFile(f);
            }}
          >
            {uploading ? (
              <div className="kb-uploading">
                <span className="kb-uploading-spinner" />
                <span>上传处理中…</span>
              </div>
            ) : (
              <div className="kb-upload-hint">
                <span className="kb-upload-icon">📤</span>
                <span>点击选择文件或拖拽到此处上传</span>
              </div>
            )}
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.txt,.md,.docx"
            style={{ display: "none" }}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadFile(f); }}
          />
        </div>
      )}
    </div>
  );
}
