import { useEffect, useRef, useCallback } from "react";
import { api } from "../api/client";
import { useChatStore } from "../stores/chatStore";


export function useChatSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const { addMessage, appendChunk, finalizeStream, setRoute, setStreaming } = useChatStore();
  const streamBufferRef = useRef("");
  const activeConvRef = useRef<string>("");
  // 消息队列：WS 未就绪时缓存，连接后重发
  const pendingQueueRef = useRef<string[]>([]);

  const flushQueue = useCallback(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    while (pendingQueueRef.current.length > 0) {
      const msg = pendingQueueRef.current.shift()!;
      ws.send(msg);
    }
  }, []);

  const connect = useCallback(() => {
    // 防止重复建连
    const existing = wsRef.current;
    if (existing && (existing.readyState === WebSocket.OPEN || existing.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const ws = new WebSocket(api.wsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      flushQueue(); // 连接成功后把积压的消息发出去
    };

    ws.onmessage = (e) => {
      let data: any;
      try {
        data = JSON.parse(e.data);
      } catch {
        return;
      }
      const convId = activeConvRef.current;

      switch (data.type) {
        case "route_selected":
          setRoute(`${data.path} · ${data.intent || ""}`);
          break;

        case "agent_reply_chunk":
          streamBufferRef.current += data.text || "";
          appendChunk(data.text || "");
          break;

        case "agent_reply_done": {
          const finalText = (streamBufferRef.current || data.text || "").trim();
          streamBufferRef.current = "";
          finalizeStream(convId, finalText, data.turn_id);
          break;
        }

        case "error":
          // 显示服务端错误，同时关闭 streaming 状态
          if (convId) {
            finalizeStream(convId, `⚠️ 服务器错误：${data.message || "未知错误"}`, undefined);
          } else {
            setStreaming(false);
          }
          break;

        case "routing":
          // 路由开始，标记为正在等待回复
          setStreaming(true);
          break;

        case "tool_call_start":
        case "tool_call_done":
        case "turn_done":
          break;

        case "pending_action_created":
        case "pending_action_reviewed":
        case "pending_action_executed":
          break;

        case "message_catchup":
          if (data.messages?.length) {
            data.messages.forEach((m: any) => {
              addMessage(convId, {
                id: m.id || crypto.randomUUID(),
                role: m.role || (m.sender_type === "agent" ? "assistant" : "user"),
                content: m.content || "",
              });
            });
          }
          break;

        case "group_message":
          // 来自群里其他成员的实时消息
          if (data.conversation_id) {
            addMessage(data.conversation_id, {
              id: crypto.randomUUID(),
              role: "user",
              content: `[${data.sender_id}] ${data.content}`,
            });
          }
          break;
      }
    };

    ws.onerror = () => {
      console.warn("[WS] connection error, will retry in 3s");
    };

    ws.onclose = () => {
      setTimeout(connect, 3000); // 断线自动重连
    };
  }, [addMessage, appendChunk, finalizeStream, setRoute, setStreaming, flushQueue]);

  useEffect(() => {
    connect();
    return () => {
      // 组件卸载时关闭（不触发重连）
      const ws = wsRef.current;
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
    };
  }, [connect]);

  const sendMessage = useCallback(
    (
      text: string,
      convId: string,
      options: {
        agentId?: string;
        groupId?: string;
        forceAgentLoop?: boolean;
        sessionId?: string;
      } = {}
    ) => {
      activeConvRef.current = convId;

      // 先本地展示用户消息
      addMessage(convId, {
        id: crypto.randomUUID(),
        role: "user",
        content: text,
      });

      streamBufferRef.current = "";
      setStreaming(true);

      const payload = JSON.stringify({
        type: "chat_message",
        text,
        session_id: options.sessionId || convId,
        conversation_id: convId,
        agent_id: options.agentId || null,
        group_id: options.groupId || null,
        force_agent_loop: options.forceAgentLoop || false,
      });

      const ws = wsRef.current;
      if (ws?.readyState === WebSocket.OPEN) {
        ws.send(payload);
      } else {
        // WS 未就绪时入队，连接后自动发送
        pendingQueueRef.current.push(payload);
        // 如果当前未在连接，尝试重连
        if (!ws || ws.readyState === WebSocket.CLOSED) {
          connect();
        }
      }
    },
    [addMessage, connect, setStreaming]
  );

  const sendFeedback = useCallback(
    async (turnId: string, feedback: "good" | "bad" | "retry") => {
      try {
        await api.post("/feedback/", { turn_id: turnId, feedback });
      } catch {}
    },
    []
  );

  return { sendMessage, sendFeedback };
}
