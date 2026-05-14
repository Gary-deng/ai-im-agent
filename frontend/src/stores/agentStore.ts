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
  daily_call_budget?: number;
  daily_quota?: number;
  visibility: string;
  status: string;
  created_at: string;
}

export interface TemplateCatalogItem {
  key: string;
  name: string;
  category: string;
  description: string;
  welcome_message: string;
  system_prompt: string;
  default_model_id: string;
  default_temperature: number;
  default_tools_config: Record<string, boolean>;
  recommended_kb_mode: string;
  requires_approval_tools: string[];
  starter_questions: string[];
  suggested_tone: string;
  recommended_for: string[];
}

export interface ModelOption {
  id: string;
  label: string;
  free: boolean;
}

export interface ProviderMeta {
  provider: string;
  provider_label: string;
  base_url: string;
  current: string;
  models: ModelOption[];
}

export interface ToolMeta {
  key: string;
  label: string;
  description: string;
  risk_level: string;
  require_approval: boolean;
  recommended_for: string[];
}

export interface KbMeta {
  id: string;
  name: string;
  description: string;
}

export interface BuilderDraft {
  template_key: string | null;
  template_reason: string;
  goal: string;
  audience: string;
  tone: string;
  needs_kb: boolean;
  selected_kb_ids: string[];
  allowed_tools: Record<string, boolean>;
  tool_reasons: Record<string, string>;
  approval_policy: Record<string, boolean>;
  system_prompt: string;
  welcome_message: string;
  name: string;
  description: string;
  model_id: string;
  temperature: number;
  kb_must_cite: boolean;
  web_search_enabled: boolean;
  kb_ids: string[];
  missing_fields: string[];
  ready_to_create: boolean;
}

export interface BuilderSession {
  builder_session_id: string;
  template_key: string | null;
  messages: { role: "assistant" | "user"; content: string }[];
  draft: BuilderDraft;
  agent_payload: Partial<Agent>;
}

interface AgentState {
  agents: Agent[];
  loading: boolean;
  templateCatalog: TemplateCatalogItem[];
  builderSession: BuilderSession | null;
  builderDraft: BuilderDraft | null;
  fetchAgents: () => Promise<void>;
  fetchTemplateCatalog: () => Promise<void>;
  createAgent: (data: Partial<Agent>) => Promise<Agent>;
  updateAgent: (id: string, data: Partial<Agent>) => Promise<Agent>;
  deleteAgent: (id: string) => Promise<void>;
  togglePause: (id: string) => Promise<void>;
  fetchBuilderMeta: () => Promise<{ templates: TemplateCatalogItem[]; tools: ToolMeta[]; kbs: KbMeta[]; provider: ProviderMeta | null }>;
  createBuilderSession: (templateKey?: string | null) => Promise<BuilderSession>;
  chatBuilder: (payload: { builder_session_id: string; message: string; selected_kb_ids?: string[] }) => Promise<BuilderSession>;
  confirmBuilder: (builder_session_id: string, draft?: BuilderDraft | null) => Promise<Agent>;
  previewBuilder: (payload: { builder_session_id: string; draft: BuilderDraft; message: string }) => Promise<{ reply: string }>;
  resetBuilder: () => void;
}

export const useAgentStore = create<AgentState>((set) => ({
  agents: [],
  loading: false,
  templateCatalog: [],
  builderSession: null,
  builderDraft: null,

  fetchAgents: async () => {
    set({ loading: true });
    try {
      const agents = await api.get<Agent[]>("/agents");
      set({ agents });
    } finally {
      set({ loading: false });
    }
  },

  fetchTemplateCatalog: async () => {
    const templateCatalog = await api.get<TemplateCatalogItem[]>("/agents/meta/templates");
    set({ templateCatalog });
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

  fetchBuilderMeta: async () => {
    // 四个接口并行；任何一个失败都不影响其他（模板优先级最高，必须显示）
    const [tplRes, toolRes, kbRes, modelsRes] = await Promise.allSettled([
      api.get<TemplateCatalogItem[]>("/agents/meta/templates"),
      api.get<ToolMeta[]>("/agents/meta/tools"),
      api.get<KbMeta[]>("/agents/meta/kbs"),
      api.get<ProviderMeta>("/agents/meta/models"),
    ]);
    const templates = tplRes.status === "fulfilled" ? tplRes.value : [];
    const tools = toolRes.status === "fulfilled" ? toolRes.value : [];
    const kbs = kbRes.status === "fulfilled" ? kbRes.value : [];
    const provider = modelsRes.status === "fulfilled" ? modelsRes.value : null;
    if (tplRes.status === "rejected") {
      console.error("[agent] 模板加载失败:", tplRes.reason);
    }
    if (modelsRes.status === "rejected") {
      console.error("[agent] 模型清单加载失败:", modelsRes.reason);
    }
    set({ templateCatalog: templates });
    return { templates, tools, kbs, provider };
  },

  createBuilderSession: async (templateKey) => {
    const session = await api.post<BuilderSession>("/agents/builder/sessions", {
      template_key: templateKey ?? null,
    });
    set({ builderSession: session, builderDraft: session.draft });
    return session;
  },

  chatBuilder: async (payload) => {
    const session = await api.post<BuilderSession>("/agents/builder/chat", payload);
    set({ builderSession: session, builderDraft: session.draft });
    return session;
  },

  confirmBuilder: async (builder_session_id, draft) => {
    const agent = await api.post<Agent>("/agents/builder/confirm", {
      builder_session_id,
      draft: draft ?? undefined,
    });
    set((s) => ({
      agents: [agent, ...s.agents],
      builderSession: null,
      builderDraft: null,
    }));
    return agent;
  },

  previewBuilder: async (payload) => {
    return api.post<{ reply: string }>("/agents/builder/preview", payload);
  },

  resetBuilder: () => {
    set({ builderSession: null, builderDraft: null });
  },
}));
