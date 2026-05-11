import { ChatMessage } from "../types";
import { MessageBubble } from "./MessageBubble";

type Props = {
  messages: ChatMessage[];
  streamingText: string;
  onFeedback: (feedback: "good" | "bad" | "retry") => void;
};

export function ChatWindow({ messages, streamingText, onFeedback }: Props) {
  return (
    <div className="messages">
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} onFeedback={onFeedback} />
      ))}
      {streamingText && (
        <div className="msg assistant">
          <b>助手：</b>
          {streamingText}
          ▌
        </div>
      )}
    </div>
  );
}
