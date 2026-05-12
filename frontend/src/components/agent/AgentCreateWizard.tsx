import { useEffect, useMemo, useState } from "react";
import {
  BuilderDraft,
  KbMeta,
  TemplateCatalogItem,
  ToolMeta,
  useAgentStore,
} from "../../stores/agentStore";

interface Props {
  onClose: () => void;
  onCreated: (agentId: string) => void;
}

type Mode = "templates" | "editor" | "builder";

const TOOL_LABELS: Record<string, string> = {
  get_user_profile: "读取用户画像",
  search_knowledge_base: "搜索知识库",
  summarize_conversation: "总结对话",
  translate_text: "翻译文本",
  web_search: "联网搜索",
  escalate_to_human: "转人工",
  post_to_moments: "发布朋友圈",
  post_to_plaza: "发布广场",
  list_user_groups: "列出群聊",
  summarize_group_chat: "总结群聊",
  send_summary_to_group: "发送群聊总结",
};

// 模板卡片图标映射（按 key 匹配；前端补一份图标，与后端模板配套）
const TEMPLATE_ICONS: Record<string, string> = {
  summary: "📝",
  sales: "💼",
  operations: "📢",
  customer_service: "🎧",
  group_summary: "👥",
  kb_agent: "📚",
  general: "🤖",
};

// 自定义卡（不依赖后端模板列表）
const CUSTOM_CARD = {
  key: "__custom__",
  icon: "✨",
  name: "自定义",
  description: "从空白开始，自行配置 Prompt、模型、工具和知识库。",
  tags: ["完全自定义"],
};

const emptyForm = {
  name: "",
  description: "",
  welcome_message: "",
  system_prompt: "",
  model_id: "gpt-4o-mini",
  temperature: 0.2,
  kb_must_cite: false,
  web_search_enabled: false,
  kb_ids: [] as string[],
  tools_config: {} as Record<string, boolean>,
};

export function AgentCreateWizard({ onClose, onCreated }: Props) {
  const {
    createAgent,
    fetchBuilderMeta,
    createBuilderSession,
    chatBuilder,
    confirmBuilder,
    previewBuilder,
    resetBuilder,
  } = useAgentStore();

  const [mode, setMode] = useState<Mode>("templates");
  const [templates, setTemplates] = useState<TemplateCatalogItem[]>([]);
  const [tools, setTools] = useState<ToolMeta[]>([]);
  const [kbs, setKbs] = useState<KbMeta[]>([]);
  const [loadingMeta, setLoadingMeta] = useState(true);

  // 表单 & 提交状态
  const [form, setForm] = useState(emptyForm);
  const [selectedKbIds, setSelectedKbIds] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [creatingTplKey, setCreatingTplKey] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [activeTpl, setActiveTpl] = useState<TemplateCatalogItem | null>(null);

  // Builder 对话引导（次要入口，保留原能力）
  const [builderOpen, setBuilderOpen] = useState(false);
  const [builderSessionId, setBuilderSessionId] = useState("");
  const [builderMessages, setBuilderMessages] = useState<{ role: "assistant" | "user"; content: string }[]>([]);
  const [builderDraft, setBuilderDraft] = useState<BuilderDraft | null>(null);
  const [builderInput, setBuilderInput] = useState("");
  const [builderBusy, setBuilderBusy] = useState(false);

  // 预览
  const [previewMessage, setPreviewMessage] = useState("请介绍一下你能帮我做什么。");
  const [previewReply, setPreviewReply] = useState("");
  const [previewing, setPreviewing] = useState(false);

  useEffect(() => {
    let mounted = true;
    setLoadingMeta(true);
    fetchBuilderMeta()
      .then((meta) => {
        if (!mounted) return;
        setTemplates(meta.templates);
        setTools(meta.tools);
        setKbs(meta.kbs);
      })
      .catch((e) => {
        if (!mounted) return;
        console.error("[AgentCreateWizard] 元数据加载失败:", e);
        setError("模板加载失败，可使用「自定义」从空白创建");
      })
      .finally(() => {
        if (mounted) setLoadingMeta(false);
      });

    return () => {
      mounted = false;
      resetBuilder();
    };
  }, []);

  const toolMetaMap = useMemo(() => {
    const map = new Map<string, ToolMeta>();
    tools.forEach((tool) => map.set(tool.key, tool));
    return map;
  }, [tools]);

  // ---- 模板 → 表单填充 ----
  const applyTemplateToForm = (template: TemplateCatalogItem) => {
    setActiveTpl(template);
    setPreviewReply("");
    setForm({
      name: template.name,
      description: template.description,
      welcome_message: template.welcome_message,
      system_prompt: "", // 后端 finalize 时会按 template_key 填充
      model_id: template.default_model_id,
      temperature: template.default_temperature,
      kb_must_cite: template.recommended_kb_mode === "required",
      web_search_enabled: !!template.default_tools_config.web_search,
      kb_ids: [],
      tools_config: { ...template.default_tools_config },
    });
    setSelectedKbIds([]);
  };

  // ---- 一键创建：直接用模板默认配置建 Agent ----
  const quickCreate = async (template: TemplateCatalogItem) => {
    setError("");
    setCreatingTplKey(template.key);
    try {
      const agent = await createAgent({
        name: template.name,
        description: template.description,
        welcome_message: template.welcome_message,
        model_id: template.default_model_id,
        temperature: template.default_temperature,
        tools_config: { ...template.default_tools_config },
        kb_must_cite: template.recommended_kb_mode === "required",
        web_search_enabled: !!template.default_tools_config.web_search,
        kb_ids: [],
      });
      onCreated(agent.id);
    } catch (e: any) {
      setError(e.message || "创建失败");
    } finally {
      setCreatingTplKey(null);
    }
  };

  // ---- 跳到高级编辑（带模板预填） ----
  const editFromTemplate = (template: TemplateCatalogItem) => {
    applyTemplateToForm(template);
    setMode("editor");
  };

  // ---- 自定义（空表单 → 编辑） ----
  const startCustom = () => {
    setActiveTpl(null);
    setForm(emptyForm);
    setSelectedKbIds([]);
    setPreviewReply("");
    setMode("editor");
  };

  // ---- 保存（高级编辑提交） ----
  const submitEditor = async () => {
    if (!form.name.trim()) {
      setError("请填写 Agent 名称");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const agent = await createAgent({ ...form, kb_ids: selectedKbIds });
      onCreated(agent.id);
    } catch (e: any) {
      setError(e.message || "创建失败");
    } finally {
      setSubmitting(false);
    }
  };

  // ---- Builder 对话（次要入口，保留原能力） ----
  const syncDraftToForm = (draft: BuilderDraft) => {
    const nextKbIds = draft.selected_kb_ids || draft.kb_ids || [];
    setBuilderDraft(draft);
    setSelectedKbIds(nextKbIds);
    setForm({
      name: draft.name || "",
      description: draft.description || "",
      welcome_message: draft.welcome_message || "",
      system_prompt: draft.system_prompt || "",
      model_id: draft.model_id || "gpt-4o-mini",
      temperature: draft.temperature ?? 0.2,
      kb_must_cite: !!draft.kb_must_cite,
      web_search_enabled: !!draft.web_search_enabled,
      kb_ids: nextKbIds,
      tools_config: { ...(draft.allowed_tools || {}) },
    });
  };

  const openBuilder = async () => {
    setBuilderBusy(true);
    setError("");
    try {
      const session = await createBuilderSession(activeTpl?.key || null);
      setBuilderSessionId(session.builder_session_id);
      setBuilderMessages(session.messages);
      syncDraftToForm(session.draft);
      setBuilderOpen(true);
      setMode("builder");
    } catch (e: any) {
      setError(e.message || "Builder 启动失败");
    } finally {
      setBuilderBusy(false);
    }
  };

  const sendBuilder = async () => {
    if (!builderSessionId || !builderInput.trim()) return;
    setBuilderBusy(true);
    try {
      const session = await chatBuilder({
        builder_session_id: builderSessionId,
        message: builderInput.trim(),
        selected_kb_ids: selectedKbIds,
      });
      setBuilderMessages(session.messages);
      syncDraftToForm(session.draft);
      setBuilderInput("");
    } catch (e: any) {
      setError(e.message || "Builder 对话失败");
    } finally {
      setBuilderBusy(false);
    }
  };

  const confirmFromBuilder = async () => {
    if (!builderSessionId || !builderDraft) return;
    setSubmitting(true);
    try {
      const agent = await confirmBuilder(builderSessionId, {
        ...builderDraft,
        name: form.name,
        description: form.description,
        welcome_message: form.welcome_message,
        system_prompt: form.system_prompt,
        model_id: form.model_id,
        temperature: form.temperature,
        kb_must_cite: form.kb_must_cite,
        web_search_enabled: form.web_search_enabled,
        selected_kb_ids: selectedKbIds,
        kb_ids: selectedKbIds,
        allowed_tools: form.tools_config,
      });
      onCreated(agent.id);
    } catch (e: any) {
      setError(e.message || "创建失败");
    } finally {
      setSubmitting(false);
    }
  };

  // ---- 预览 ----
  const runPreview = async () => {
    if (!builderSessionId) return;
    setPreviewing(true);
    try {
      const draftForPreview: BuilderDraft = {
        ...(builderDraft as BuilderDraft),
        name: form.name,
        description: form.description,
        welcome_message: form.welcome_message,
        system_prompt: form.system_prompt,
        model_id: form.model_id,
        temperature: form.temperature,
        kb_must_cite: form.kb_must_cite,
        web_search_enabled: form.web_search_enabled,
        selected_kb_ids: selectedKbIds,
        kb_ids: selectedKbIds,
        allowed_tools: form.tools_config,
      };
      const result = await previewBuilder({
        builder_session_id: builderSessionId,
        draft: draftForPreview,
        message: previewMessage.trim(),
      });
      setPreviewReply(result.reply);
    } catch (e: any) {
      setError(e.message || "预览失败");
    } finally {
      setPreviewing(false);
    }
  };

  const toggleKb = (kbId: string, checked: boolean) => {
    const next = checked ? [...selectedKbIds, kbId] : selectedKbIds.filter((id) => id !== kbId);
    setSelectedKbIds(next);
    setForm((prev) => ({ ...prev, kb_ids: next }));
  };

  const toggleTool = (toolKey: string, checked: boolean) => {
    setForm((prev) => ({
      ...prev,
      tools_config: { ...prev.tools_config, [toolKey]: checked },
    }));
  };

  return (
    <div className="wizard-overlay" onClick={onClose}>
      <div className="wizard-card agent-create-card" onClick={(e) => e.stopPropagation()}>
        <div className="wizard-header">
          <div className="wizard-header-titles">
            <h3>新建 Agent</h3>
            {mode !== "templates" && (
              <button className="back-link" onClick={() => { setMode("templates"); setError(""); }}>
                ← 返回模板
              </button>
            )}
          </div>
          <button className="wizard-close" onClick={onClose}>×</button>
        </div>

        {loadingMeta ? (
          <div className="wizard-body">
            <div className="meta-loading">
              <div className="loading-spinner" />
              <p>正在加载模板…</p>
            </div>
          </div>
        ) : (
          <div className="wizard-body">
            {/* ============ Mode 1: 模板网格（一键创建） ============ */}
            {mode === "templates" && (
              <div className="templates-mode">
                <p className="templates-tip">选择一个模板一键创建，或选择自定义自行配置。</p>
                <div className="template-cards-grid">
                  {templates.map((t) => (
                    <div key={t.key} className="tpl-card">
                      <div className="tpl-card-icon">{TEMPLATE_ICONS[t.key] || "🤖"}</div>
                      <div className="tpl-card-name">{t.name}</div>
                      <div className="tpl-card-desc">{t.description}</div>
                      <div className="tpl-card-tags">
                        {t.recommended_for.slice(0, 3).map((tag) => (
                          <span key={tag} className="tpl-card-tag">{tag}</span>
                        ))}
                      </div>
                      <div className="tpl-card-actions">
                        <button
                          className="btn-primary tpl-btn-primary"
                          disabled={creatingTplKey === t.key}
                          onClick={() => quickCreate(t)}
                        >
                          {creatingTplKey === t.key ? "创建中…" : "立即创建"}
                        </button>
                        <button
                          className="btn-secondary tpl-btn-secondary"
                          disabled={!!creatingTplKey}
                          onClick={() => editFromTemplate(t)}
                        >
                          先调整再创建
                        </button>
                      </div>
                    </div>
                  ))}

                  {/* 自定义卡片 */}
                  <div className="tpl-card tpl-card-custom" onClick={startCustom}>
                    <div className="tpl-card-icon">{CUSTOM_CARD.icon}</div>
                    <div className="tpl-card-name">{CUSTOM_CARD.name}</div>
                    <div className="tpl-card-desc">{CUSTOM_CARD.description}</div>
                    <div className="tpl-card-tags">
                      {CUSTOM_CARD.tags.map((tag) => (
                        <span key={tag} className="tpl-card-tag">{tag}</span>
                      ))}
                    </div>
                    <div className="tpl-card-actions">
                      <button className="btn-primary tpl-btn-primary">从空白开始</button>
                    </div>
                  </div>
                </div>

                {error && <div className="form-error">{error}</div>}
              </div>
            )}

            {/* ============ Mode 2: 高级编辑 ============ */}
            {mode === "editor" && (
              <div className="editor-mode">
                {activeTpl && (
                  <div className="editor-template-tag">
                    基于模板：<strong>{TEMPLATE_ICONS[activeTpl.key] || "🤖"} {activeTpl.name}</strong>
                  </div>
                )}

                <div className="config-form">
                  <label>名称 *</label>
                  <input
                    type="text"
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    placeholder="例如：销售小助手"
                  />

                  <label>简介</label>
                  <input
                    type="text"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    placeholder="一句话描述这个 Agent 的用途"
                  />

                  <label>欢迎语</label>
                  <input
                    type="text"
                    value={form.welcome_message}
                    onChange={(e) => setForm({ ...form, welcome_message: e.target.value })}
                  />

                  <label>系统提示词（Prompt）</label>
                  <textarea
                    rows={6}
                    value={form.system_prompt}
                    onChange={(e) => setForm({ ...form, system_prompt: e.target.value })}
                    placeholder={activeTpl ? "留空将使用模板内置 Prompt" : "请输入让 Agent 扮演的角色和行为指令…"}
                  />

                  <div className="form-row-grid">
                    <div>
                      <label>模型</label>
                      <select
                        value={form.model_id}
                        onChange={(e) => setForm({ ...form, model_id: e.target.value })}
                      >
                        <option value="gpt-4o-mini">GPT-4o mini（推荐）</option>
                        <option value="gpt-4o">GPT-4o（高质量）</option>
                      </select>
                    </div>
                    <div>
                      <label>温度（{form.temperature.toFixed(2)}）</label>
                      <input
                        type="range"
                        min={0}
                        max={1}
                        step={0.05}
                        value={form.temperature}
                        onChange={(e) => setForm({ ...form, temperature: parseFloat(e.target.value) })}
                      />
                    </div>
                  </div>

                  <label>工具权限</label>
                  <div className="perm-list">
                    {tools.map((tool) => (
                      <label key={tool.key} className="perm-item">
                        <input
                          type="checkbox"
                          checked={!!form.tools_config[tool.key]}
                          onChange={(e) => toggleTool(tool.key, e.target.checked)}
                        />
                        <span>{TOOL_LABELS[tool.key] || tool.label}</span>
                        {tool.require_approval && <small className="risk-tag">需审批</small>}
                      </label>
                    ))}
                  </div>

                  <label className="perm-item">
                    <input
                      type="checkbox"
                      checked={form.web_search_enabled}
                      onChange={(e) => setForm({ ...form, web_search_enabled: e.target.checked })}
                    />
                    开启联网搜索
                  </label>

                  <label className="perm-item">
                    <input
                      type="checkbox"
                      checked={form.kb_must_cite}
                      onChange={(e) => setForm({ ...form, kb_must_cite: e.target.checked })}
                    />
                    强制引用知识库（仅回答 KB 内内容）
                  </label>

                  {kbs.length > 0 && (
                    <>
                      <label>绑定知识库</label>
                      <div className="builder-chip-list">
                        {kbs.map((kb) => {
                          const checked = selectedKbIds.includes(kb.id);
                          return (
                            <label key={kb.id} className={`builder-chip ${checked ? "selected" : ""}`}>
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => toggleKb(kb.id, e.target.checked)}
                              />
                              {kb.name}
                            </label>
                          );
                        })}
                      </div>
                    </>
                  )}
                </div>

                {error && <div className="form-error">{error}</div>}

                <div className="editor-footer">
                  <button className="link-btn" onClick={openBuilder} disabled={builderBusy}>
                    💬 改用 Builder 对话引导我配置
                  </button>
                  <div className="editor-footer-actions">
                    <button className="btn-secondary" onClick={() => setMode("templates")}>
                      返回模板
                    </button>
                    <button className="btn-primary" onClick={submitEditor} disabled={submitting}>
                      {submitting ? "创建中…" : "✓ 完成创建"}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* ============ Mode 3: Builder 对话引导 ============ */}
            {mode === "builder" && (
              <div className="builder-mode-simple">
                <div className="builder-chat-area">
                  <div className="builder-messages">
                    {builderMessages.length === 0 ? (
                      <p className="builder-empty">Builder 正在准备…</p>
                    ) : (
                      builderMessages.map((m, i) => (
                        <div key={i} className={`builder-message ${m.role}`}>
                          <div className="builder-message-role">{m.role === "assistant" ? "Builder" : "你"}</div>
                          <div className="builder-message-body">{m.content}</div>
                        </div>
                      ))
                    )}
                  </div>
                  <div className="builder-input-box">
                    <textarea
                      rows={3}
                      value={builderInput}
                      onChange={(e) => setBuilderInput(e.target.value)}
                      placeholder="告诉 Builder 这个 Agent 的目标、服务对象、特殊要求…"
                    />
                    <div className="builder-input-actions">
                      <button className="btn-primary" onClick={sendBuilder} disabled={builderBusy || !builderInput.trim()}>
                        {builderBusy ? "整理中…" : "继续澄清"}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="builder-draft-side">
                  <div className="builder-panel-header">
                    <h4>实时草案</h4>
                    {builderDraft?.ready_to_create ? (
                      <span className="draft-ready-tag">可创建</span>
                    ) : (
                      <span className="draft-pending-tag">待完善</span>
                    )}
                  </div>

                  {builderDraft && (
                    <>
                      <div className="builder-draft-summary">
                        <div><span>名称</span><strong>{builderDraft.name || "—"}</strong></div>
                        <div><span>目标</span><strong>{builderDraft.goal || "—"}</strong></div>
                        <div><span>服务对象</span><strong>{builderDraft.audience || "—"}</strong></div>
                        <div><span>缺失字段</span><strong>{builderDraft.missing_fields.join("、") || "无"}</strong></div>
                      </div>

                      {builderSessionId && (
                        <div className="builder-preview-test">
                          <strong>创建前预览</strong>
                          <textarea
                            rows={2}
                            value={previewMessage}
                            onChange={(e) => setPreviewMessage(e.target.value)}
                          />
                          <button className="btn-secondary" onClick={runPreview} disabled={previewing || !previewMessage.trim()}>
                            {previewing ? "预览中…" : "测试一下"}
                          </button>
                          {previewReply && (
                            <div className="builder-preview-output">
                              <span>预览回复</span>
                              <pre>{previewReply}</pre>
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  )}

                  {error && <div className="form-error">{error}</div>}

                  <div className="editor-footer-actions" style={{ marginTop: 12 }}>
                    <button className="btn-secondary" onClick={() => setMode("editor")}>
                      切到表单编辑
                    </button>
                    <button
                      className="btn-primary"
                      onClick={confirmFromBuilder}
                      disabled={!builderDraft?.ready_to_create || submitting}
                    >
                      {submitting ? "创建中…" : "✓ 确认创建"}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
