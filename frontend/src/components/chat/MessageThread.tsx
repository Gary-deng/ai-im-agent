import { useEffect, useRef } from "react";
import { MessageBubble } from "./MessageBubble";
import { useChatStore } from "../../stores/chatStore";
import { useAuthStore } from "../../stores/authStore";
import { api } from "../../api/client";

interface Props {
  convId: string;
  agentId?: string;
  isGroup?: boolean;
  onFeedback: (turnId: string, fb: "good" | "bad" | "retry") => void;
  onSend: (text: string) => void;
}

export function MessageThread({ convId, agentId, isGroup, onFeedback, onSend }: Props) {
  const { getMessages, streamingText, isStreaming, addMessage, messages } = useChatStore();
  const currentUserId = useAuthStore((s) => s.user?.id);
  const msgs = getMessages(convId);
  const bottomRef = useRef<HTMLDivElement>(null);

  // 切换会话时从 API 加载历史消息
  useEffect(() => {
    if (!convId) return;
    const existing = messages[convId];
    if (existing && existing.length > 0) {
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: "auto" }), 50);
      return;
    }
    api
      .get<any[]>(`/conversations/${convId}/messages?limit=100`)
      .then((data) => {
        data.forEach((m) => {
          const senderId: string = m.sender_id || "";
          const senderName: string = m.sender_name || "";
          // 群聊：发送人是自己 → user(右)，否则 → assistant(左)
          // Agent 私聊：sender_type=agent → assistant
          let role: "user" | "assistant" = "user";
          if (m.sender_type === "agent" || m.role === "assistant") {
            role = "assistant";
          } else if (senderId && senderId !== currentUserId) {
            // 群聊或私聊中，对方发的消息一律显示在左侧
            role = "assistant";
          }

          addMessage(convId, {
            id: m.id || crypto.randomUUID(),
            role,
            content: m.content || "",
            content_type: m.content_type,
            senderId,
            senderName: role === "assistant" && (isGroup || m.sender_type !== "agent") ? senderName : undefined,
          });
        });
      })
      .catch(() => {});
  }, [convId]);

  // 新消息自动滚底
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs.length, streamingText, isStreaming]);

  return (
    <div className="message-thread">
      {msgs.length === 0 && !streamingText && (
        <div className="thread-empty">
          <div className="empty-icon">💬</div>
          <p>开始对话吧</p>
        </div>
      )}

      {msgs.map((msg) => (
        <MessageBubble
          key={msg.id}
          role={msg.role}
          content={msg.content}
          turnId={msg.turnId}
          senderName={msg.senderName}
          onFeedback={msg.role === "assistant" ? onFeedback : undefined}
        />
      ))}

      {/* 等待回复中：Thinking 动画（已发送但尚无流式内容） */}
      {isStreaming && !streamingText && (
        <div className="bubble-wrap assistant">
          <div className="bubble assistant">
            <span className="bubble-avatar">🤖</span>
            <div className="bubble-body thinking-indicator">
              <span className="thinking-dot" />
              <span className="thinking-dot" />
              <span className="thinking-dot" />
            </div>
          </div>
        </div>
      )}

      {/* 流式输出气泡 */}
      {streamingText && (
        <div className="bubble-wrap assistant">
          <div className="bubble assistant">
            <span className="bubble-avatar">🤖</span>
            <div className="bubble-body">
              <pre>{streamingText}</pre>
              <span className="streaming-cursor">▌</span>
            </div>
          </div>
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
