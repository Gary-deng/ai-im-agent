import { create } from "zustand";

export interface Message {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  content_type?: string;
  created_at?: string;
  turnId?: string;
  senderId?: string;   // 原始发送人 ID（群聊区分左右用）
  senderName?: string; // 显示名
}

export interface Conversation {
  id: string;
  type: "private" | "group" | "agent_dm";
  name: string;
  avatar?: string;
  agent_id?: string;
  lastMessage?: string;
  unread?: number;
}

interface ChatState {
  conversations: Conversation[];
  activeConvId: string | null;
  messages: Record<string, Message[]>;
  streamingText: string;
  isStreaming: boolean;
  route: string;

  setConversations: (convs: Conversation[]) => void;
  setActiveConv: (id: string) => void;
  addMessage: (convId: string, msg: Message) => void;
  appendChunk: (chunk: string) => void;
  finalizeStream: (convId: string, text: string, turnId?: string) => void;
  setStreaming: (v: boolean) => void;
  setRoute: (r: string) => void;
  getMessages: (convId: string) => Message[];
}

export const useChatStore = create<ChatState>((set, get) => ({
  conversations: [],
  activeConvId: null,
  messages: {},
  streamingText: "",
  isStreaming: false,
  route: "",

  setConversations: (convs) => set({ conversations: convs }),
  setActiveConv: (id) => set({ activeConvId: id }),

  addMessage: (convId, msg) =>
    set((s) => ({
      messages: {
        ...s.messages,
        [convId]: [...(s.messages[convId] || []), msg],
      },
    })),

  appendChunk: (chunk) =>
    set((s) => ({ streamingText: s.streamingText + chunk, isStreaming: true })),

  finalizeStream: (convId, text, turnId) => {
    set((s) => {
      const finalText = (s.streamingText || text || "").trim();
      const newMsg: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: finalText || "（回复为空，可点击重试）",
        turnId,
      };
      return {
        streamingText: "",
        isStreaming: false,
        messages: {
          ...s.messages,
          [convId]: [...(s.messages[convId] || []), newMsg],
        },
      };
    });
  },

  setStreaming: (v) => set({ isStreaming: v }),
  setRoute: (r) => set({ route: r }),

  getMessages: (convId) => get().messages[convId] || [],
}));
