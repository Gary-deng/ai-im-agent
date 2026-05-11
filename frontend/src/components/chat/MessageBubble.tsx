interface Props {
  role: "user" | "assistant" | "system";
  content: string;
  turnId?: string;
  senderName?: string;
  onFeedback?: (turnId: string, fb: "good" | "bad" | "retry") => void;
}

export function MessageBubble({ role, content, turnId, senderName, onFeedback }: Props) {
  return (
    <div className={`bubble-wrap ${role}`}>
      <div className={`bubble ${role}`}>
        {role === "assistant" && <span className="bubble-avatar">🤖</span>}
        <div className="bubble-body">
          {/* 群聊左侧消息显示发送人名 */}
          {role === "assistant" && senderName && (
            <div className="bubble-sender-name">{senderName}</div>
          )}
          <pre>{content}</pre>
          {role === "assistant" && turnId && onFeedback && (
            <div className="bubble-feedback">
              <button onClick={() => onFeedback(turnId, "good")} title="有帮助">👍</button>
              <button onClick={() => onFeedback(turnId, "bad")} title="没帮助">👎</button>
              <button onClick={() => onFeedback(turnId, "retry")} title="重新生成">↩️</button>
            </div>
          )}
        </div>
        {role === "user" && (
          <span className="bubble-avatar user" title={senderName || "我"}>
            {senderName ? senderName.slice(0, 1).toUpperCase() : "😊"}
          </span>
        )}
      </div>
    </div>
  );
}
