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
      pollRef.current = setInterval(fetchDocs, 3000);
    }
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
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

  const STATUS_ICON: Record<string, string> = {
    pending: "⏳", parsing: "📄", chunking: "✂️",
    embedding: "🧮", ready: "✅", failed: "❌",
  };

  return (
    <div className="kb-uploader">
      <h4>知识库管理</h4>

      {/* KB 列表 */}
      <div className="kb-tabs">
        {kbs.map((kb) => (
          <button
            key={kb.id}
            className={`kb-tab ${activeKbId === kb.id ? "active" : ""}`}
            onClick={() => setActiveKbId(kb.id)}
          >
            {kb.name}
            {onKbSelected && (
              <input
                type="checkbox"
                checked={selectedKbIds.includes(kb.id)}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => {
                  const next = e.target.checked
                    ? [...selectedKbIds, kb.id]
                    : selectedKbIds.filter((id) => id !== kb.id);
                  onKbSelected(next);
                }}
              />
            )}
          </button>
        ))}
      </div>

      {/* 创建 KB */}
      <div className="kb-create-row">
        <input
          type="text" placeholder="新建知识库名称"
          value={newKbName} onChange={(e) => setNewKbName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && createKb()}
        />
        <button onClick={createKb} disabled={creating || !newKbName.trim()}>
          {creating ? "创建中…" : "+ 新建"}
        </button>
      </div>

      {/* 文档列表 */}
      {activeKbId && (
        <div className="doc-list">
          {docs.length === 0 && <p className="doc-empty">暂无文档，上传第一个文件吧</p>}
          {docs.map((doc) => (
            <div key={doc.id} className="doc-item">
              <span className="doc-status">{STATUS_ICON[doc.status] || "?"}</span>
              <span className="doc-name">{doc.filename}</span>
              <span className="doc-chunks">
                {doc.status === "ready" ? `${doc.chunk_count} 块` : doc.status}
              </span>
              {doc.error_msg && <span className="doc-error" title={doc.error_msg}>⚠️</span>}
            </div>
          ))}

          {/* 上传区 */}
          <div
            className="upload-zone"
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files[0];
              if (f) uploadFile(f);
            }}
          >
            {uploading ? "上传中…" : "点击或拖拽上传文档（PDF / TXT / MD / DOCX）"}
          </div>
          <input
            ref={fileRef} type="file"
            accept=".pdf,.txt,.md,.docx"
            style={{ display: "none" }}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadFile(f); }}
          />
        </div>
      )}

      {error && <div className="form-error">{error}</div>}
    </div>
  );
}
