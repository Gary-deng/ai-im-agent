import { create } from "zustand";
import { api } from "../api/client";

export interface Agent {
  id: string;
  owner_id: string;
  name: string;
  avatar_url: string;
  description: string;
  welcome_message: string;
  system_prompt: string;
  model_id: string;
  temperature: number;
  max_tokens: number;
  tools_config: Record<string, boolean | string>;
  kb_ids: string[];
  kb_top_k: number;
  kb_must_cite: boolean;
  web_search_enabled: boolean;
  web_search_quota: number;
  daily_call_budget: number;
  visibility: string;
  status: string;
  created_at: string;
}

interface AgentState {
  agents: Agent[];
  loading: boolean;
  fetchAgents: () => Promise<void>;
  createAgent: (data: Partial<Agent>) => Promise<Agent>;
  updateAgent: (id: string, data: Partial<Agent>) => Promise<Agent>;
  deleteAgent: (id: string) => Promise<void>;
  togglePause: (id: string) => Promise<void>;
}

export const useAgentStore = create<AgentState>((set, get) => ({
  agents: [],
  loading: false,

  fetchAgents: async () => {
    set({ loading: true });
    try {
      const agents = await api.get<Agent[]>("/agents");
      set({ agents });
    } finally {
      set({ loading: false });
    }
  },

  createAgent: async (data) => {
    const agent = await api.post<Agent>("/agents", data);
    set((s) => ({ agents: [agent, ...s.agents] }));
    return agent;
  },

  updateAgent: async (id, data) => {
    const agent = await api.put<Agent>(`/agents/${id}`, data);
    set((s) => ({ agents: s.agents.map((a) => (a.id === id ? agent : a)) }));
    return agent;
  },

  deleteAgent: async (id) => {
    await api.delete(`/agents/${id}`);
    set((s) => ({ agents: s.agents.filter((a) => a.id !== id) }));
  },

  togglePause: async (id) => {
    const res = await api.post<{ status: string }>(`/agents/${id}/pause`);
    set((s) => ({
      agents: s.agents.map((a) => (a.id === id ? { ...a, status: res.status } : a)),
    }));
  },
}));
