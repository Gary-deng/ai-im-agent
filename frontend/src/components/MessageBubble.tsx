import { ChatMessage } from "../types";

type Props = {
  message: ChatMessage;
  onFeedback: (feedback: "good" | "bad" | "retry") => void;
};

export function MessageBubble({ message, onFeedback }: Props) {
  return (
    <div className={`msg ${message.role}`}>
      <b>{message.role === "user" ? "你" : "助手"}：</b>
      {message.text}
      {message.role === "assistant" && message.turnId && (
        <div className="feedback">
          <button onClick={() => onFeedback("good")}>👍</button>
          <button onClick={() => onFeedback("bad")}>👎</button>
          <button onClick={() => onFeedback("retry")}>↩️重试(Agent)</button>
        </div>
      )}
    </div>
  );
}
