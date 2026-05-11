import { useState } from "react";
import { api } from "../../api/client";

interface PendingAction {
  id: string;
  action_type: string;
  payload: Record<string, any>;
  expires_at: string;
  status: string;
}

interface Props {
  agentId: string;
  action: PendingAction;
  onReviewed: (result?: string) => void;
}

const ACTION_LABELS: Record<string, { icon: string; label: string; previewField?: string }> = {
  post_to_moments: { icon: "📸", label: "发布朋友圈", previewField: "content" },
  post_to_plaza: { icon: "📢", label: "发布广场帖子", previewField: "content" },
  send_summary_to_group: { icon: "📋", label: "发送总结到群聊", previewField: "summary" },
  escalate_to_human: { icon: "🙋", label: "转人工客服", previewField: "reason" },
  send_outreach_message: { icon: "📨", label: "发送外呼消息", previewField: "message" },
};

export function PendingActionCard({ agentId, action, onReviewed }: Props) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<string>("");

  const meta = ACTION_LABELS[action.action_type] || { icon: "⚙️", label: action.action_type };
  const previewText = meta.previewField ? action.payload?.[meta.previewField] : null;

  const review = async (decision: "approved" | "rejected") => {
    setLoading(true);
    try {
      const res = await api.post<any>(`/agents/${agentId}/pending-actions/${action.id}/review`, {
        decision,
        note: "",
      });
      const msg = res.execute_result || (decision === "approved" ? "✅ 已执行" : "❌ 已拒绝");
      setResult(msg);
      setTimeout(() => onReviewed(msg), 1500);
    } catch (e: any) {
      setResult(`❌ 操作失败：${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  const expiresAt = new Date(action.expires_at);
  const now = new Date();
  const expired = action.status === "expired" || expiresAt < now;

  return (
    <div className={`pending-card ${expired ? "expired" : ""}`}>
      <div className="pending-header">
        <span className="pending-icon">{meta.icon}</span>
        <strong>Agent 请求确认：{meta.label}</strong>
        {expired && <span className="expired-badge">已过期</span>}
      </div>

      {/* 文案预览 */}
      {previewText && (
        <div className="pending-preview">
          <div className="preview-label">
            {action.action_type === "post_to_plaza" && action.payload?.title && (
              <div className="preview-title">标题：{action.payload.title}</div>
            )}
            {action.action_type === "send_summary_to_group" && action.payload?.group_id && (
              <div className="preview-title">目标群：{action.payload.group_id}</div>
            )}
          </div>
          <pre className="preview-content">{previewText}</pre>
        </div>
      )}

      {result ? (
        <div className="pending-result">{result}</div>
      ) : !expired ? (
        <div className="pending-actions">
          <button className="btn-approve" onClick={() => review("approved")} disabled={loading}>
            {loading ? "处理中…" : "✓ 确认发布"}
          </button>
          <button className="btn-reject" onClick={() => review("rejected")} disabled={loading}>
            ✗ 取消
          </button>
        </div>
      ) : null}
    </div>
  );
}
