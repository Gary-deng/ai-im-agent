import { create } from "zustand";
import { api } from "../api/client";

export interface SummaryParticipant {
  user_id: string;
  role: string;
  joined_at: string;
  nickname: string;
  avatar_url: string;
}

export interface SummaryMessage {
  id: string;
  session_id: string;
  user_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  created_at: string;
}

export interface SummarySession {
  id: string;
  creator_id: string;
  title: string;
  source_type: "conversation" | "group" | "free";
  source_ids: string[];
  source_names: string[];
  status: "pending" | "generating" | "completed" | "failed";
  summary_content: string;
  participants: SummaryParticipant[];
  messages?: SummaryMessage[];
  created_at: string;
  updated_at: string;
}

export interface SummarySource {
  id: string;
  type?: string;
  name: string;
  avatar?: string;
  source_type: string;
}

interface SummaryState {
  sessions: SummarySession[];
  activeSessionId: string | null;
  messages: Record<string, SummaryMessage[]>;
  loading: boolean;
  generating: boolean;
  chatBusy: boolean;

  fetchSessions: () => Promise<void>;
  createSession: (data: {
    title: string;
    source_type: string;
    source_ids: string[];
    source_names: string[];
    invite_user_ids: string[];
  }) => Promise<SummarySession>;
  fetchSession: (id: string) => Promise<SummarySession | null>;
  generateSummary: (id: string) => Promise<void>;
  sendMessage: (id: string, content: string) => Promise<string | null>;
  inviteUsers: (id: string, userIds: string[]) => Promise<void>;
  deleteSession: (id: string) => Promise<void>;
  setActiveSession: (id: string | null) => void;
}

export const useSummaryStore = create<SummaryState>((set, get) => ({
  sessions: [],
  activeSessionId: null,
  messages: {},
  loading: false,
  generating: false,
  chatBusy: false,

  fetchSessions: async () => {
    set({ loading: true });
    try {
      const data = await api.get<{ sessions: SummarySession[] }>("/summary/sessions");
      set({ sessions: data.sessions, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  createSession: async (payload) => {
    const data = await api.post<{ ok: boolean; session: SummarySession }>(
      "/summary/sessions", payload);
    const session = data.session;
    set((s) => ({ sessions: [session, ...s.sessions], activeSessionId: session.id }));
    return session;
  },

  fetchSession: async (id) => {
    try {
      const data = await api.get<{ session: SummarySession }>(`/summary/sessions/${id}`);
      const session = data.session;
      set((s) => {
        const sessions = s.sessions.map((ss) => (ss.id === id ? session : ss));
        const messages = { ...s.messages, [id]: session.messages || [] };
        return { sessions, messages, activeSessionId: id };
      });
      return session;
    } catch {
      return null;
    }
  },

  generateSummary: async (id) => {
    set({ generating: true });
    try {
      const data = await api.post<{ ok: boolean; session: SummarySession }>(
        `/summary/sessions/${id}/generate`);
      const session = data.session;
      set((s) => {
        const sessions = s.sessions.map((ss) => (ss.id === id ? session : ss));
        return { sessions, generating: false };
      });
    } catch {
      set({ generating: false });
    }
  },

  sendMessage: async (id, content) => {
    set({ chatBusy: true });
    try {
      const data = await api.post<{ ok: boolean; reply: string }>(
        `/summary/sessions/${id}/messages`, { content });
      const reply = data.reply;
      // Refresh session to get updated messages
      await get().fetchSession(id);
      set({ chatBusy: false });
      return reply;
    } catch {
      set({ chatBusy: false });
      return null;
    }
  },

  inviteUsers: async (id, userIds) => {
    const data = await api.post<{ ok: boolean; session: SummarySession }>(
      `/summary/sessions/${id}/invite`, { user_ids: userIds });
    const session = data.session;
    set((s) => {
      const sessions = s.sessions.map((ss) => (ss.id === id ? session : ss));
      return { sessions };
    });
  },

  deleteSession: async (id) => {
    await api.delete(`/summary/sessions/${id}`);
    set((s) => ({
      sessions: s.sessions.filter((ss) => ss.id !== id),
      activeSessionId: s.activeSessionId === id ? null : s.activeSessionId,
    }));
  },

  setActiveSession: (id) => {
    set({ activeSessionId: id });
  },
}));
