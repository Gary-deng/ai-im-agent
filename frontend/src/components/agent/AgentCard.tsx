import { Agent } from "../../stores/agentStore";

interface Props {
  agent: Agent;
  onClick: () => void;
  onChat: () => void;
  onToggle: () => void;
  onDelete: () => void;
}

const MODEL_LABELS: Record<string, string> = {
  "deepseek-v4-flash": "DeepSeek V4 Flash",
  "deepseek-chat": "DeepSeek V3",
  "deepseek-reasoner": "DeepSeek R1",
  "gpt-4o-mini": "GPT-4o mini",
  "gpt-4o": "GPT-4o",
  "gpt-4": "GPT-4",
};

export function AgentCard({ agent, onClick, onChat, onToggle, onDelete }: Props) {
  const isActive = agent.status === "active";

  return (
    <div className={`agent-card ${isActive ? "" : "paused"}`} onClick={onClick}>
      <div className="agent-card-header">
        <div className="agent-avatar">
          {agent.avatar_url ? (
            <img src={agent.avatar_url} alt={agent.name} />
          ) : (
            <span>{agent.name.charAt(0)}</span>
          )}
          <span className={`status-dot ${isActive ? "active" : "paused"}`} />
        </div>
        <div className="agent-info">
          <h4>{agent.name}</h4>
          <span className="agent-model">{MODEL_LABELS[agent.model_id] || agent.model_id}</span>
        </div>
      </div>

      {agent.description && (
        <p className="agent-desc">{agent.description}</p>
      )}

      <div className="agent-tags">
        {agent.kb_ids.length > 0 && <span className="tag">📚 知识库</span>}
        {agent.web_search_enabled && <span className="tag">🌐 联网</span>}
        {agent.kb_must_cite && <span className="tag">📌 必须引用</span>}
      </div>

      <div className="agent-actions" onClick={(e) => e.stopPropagation()}>
        <button className="btn-chat" onClick={onChat} disabled={!isActive}>
          💬 发起对话
        </button>
        <button className="btn-toggle" onClick={onToggle}>
          {isActive ? "⏸ 暂停" : "▶ 启用"}
        </button>
        <button className="btn-delete" onClick={onDelete}>
          🗑
        </button>
      </div>
    </div>
  );
}
