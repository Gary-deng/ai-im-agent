import { useEffect, useMemo, useState } from "react";
import {
  BuilderDraft,
  KbMeta,
  ProviderMeta,
  TemplateCatalogItem,
  ToolMeta,
  useAgentStore,
} from "../../stores/agentStore";

interface Props {
  onClose: () => void;
  onCreated: (agentId: string) => void;
}

type Mode = "templates" | "custom_choice" | "editor" | "builder";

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
  scan_social_for_leads: "扫描线索（广场/朋友圈）",
  list_my_leads: "查看线索列表",
  update_lead_status: "更新线索状态",
  engage_lead: "评论互动线索",
  send_lead_dm: "发送私聊消息",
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

// 自定义入口卡片
const CUSTOM_CARD = {
  key: "__custom__",
  icon: "✨",
  name: "自定义创建",
  description: "从空白开始配置，或通过对话让 AI 帮你生成 Agent。",
  tags: ["灵活创建"],
};

const BUILDER_CARD = {
  key: "__choice_builder__",
  icon: "💬",
  name: "对话引导创建",
  description: "通过和 Builder 对话，描述你的需求，由 AI 帮你撰写提示词并推荐工具和知识库。",
  tags: ["AI 辅助"],
};

const emptyForm = {
  name: "",
  description: "",
  welcome_message: "",
  system_prompt: "",
  model_id: "", // 真实默认由后端 /agents/meta/models 的 current 决定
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
  const [provider, setProvider] = useState<ProviderMeta | null>(null);
  const [loadingMeta, setLoadingMeta] = useState(true);

  // 表单 & 提交状态
  const [form, setForm] = useState(emptyForm);
  const [selectedKbIds, setSelectedKbIds] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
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
        setProvider(meta.provider);
        // 同步表单的默认 model_id 为后端推荐值（避免硬编码 gpt-4o-mini）
        if (meta.provider?.current) {
          setForm((prev) => prev.model_id ? prev : { ...prev, model_id: meta.provider!.current });
        }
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
      // 直接把模板默认 Prompt 展示出来供用户审视/修改（而不是留空让后端填充）
      system_prompt: template.system_prompt || "",
      // 默认模型跟随后端 provider.current（如 glm-4-flash），后端模板里也已对齐
      model_id: provider?.current || template.default_model_id,
      temperature: template.default_temperature,
      kb_must_cite: template.recommended_kb_mode === "required",
      web_search_enabled: !!template.default_tools_config.web_search,
      kb_ids: [],
      tools_config: { ...template.default_tools_config },
    });
    setSelectedKbIds([]);
  };

  // ---- 跳到高级编辑（带模板预填） ----
  const editFromTemplate = (template: TemplateCatalogItem) => {
    applyTemplateToForm(template);
    setMode("editor");
  };

  // ---- 自定义（空表单 → 编辑） ----
  const startCustomChoice = () => {
    setError("");
    setMode("custom_choice");
  };

  // ---- 从空白开始编辑 ----
  const startCustomBlank = () => {
    setActiveTpl(null);
    setForm({ ...emptyForm, model_id: provider?.current || "" });
    setSelectedKbIds([]);
    setPreviewReply("");
    setMode("editor");
  };

  // ---- 对话引导创建（进入 Builder 模式） ----
  const startBuilderFromChoice = async () => {
    setActiveTpl(null);
    setError("");
    await openBuilder();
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
      model_id: draft.model_id || provider?.current || "",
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
                          onClick={() => editFromTemplate(t)}
                          title="进入详细配置（名称 / Prompt / 模型 / 工具权限），可在创建前修改"
                        >
                          开始配置 →
                        </button>
                      </div>
                    </div>
                  ))}

                  {/* 自定义卡片 */}
                  <div className="tpl-card tpl-card-custom" onClick={startCustomChoice}>
                    <div className="tpl-card-icon">{CUSTOM_CARD.icon}</div>
                    <div className="tpl-card-name">{CUSTOM_CARD.name}</div>
                    <div className="tpl-card-desc">{CUSTOM_CARD.description}</div>
                    <div className="tpl-card-tags">
                      {CUSTOM_CARD.tags.map((tag) => (
                        <span key={tag} className="tpl-card-tag">{tag}</span>
                      ))}
                    </div>
                    <div className="tpl-card-actions">
                      <button className="btn-primary tpl-btn-primary">开始创建</button>
                    </div>
                  </div>
                </div>

                {error && <div className="form-error">{error}</div>}
              </div>
            )}

            {/* ============ Mode: 自定义方式选择 ============ */}
            {mode === "custom_choice" && (
              <div className="custom-choice-mode">
                <p className="choice-subtitle">选择一种方式创建你的专属 Agent</p>

                <div className="choice-cards">
                  <div className="choice-card" onClick={startCustomBlank}>
                    <div className="choice-icon">✏️</div>
                    <h4>从空白开始创建</h4>
                    <p>自行填写系统提示词、选择工具权限和知识库。适合对 Prompt 工程熟悉的用户。</p>
                    <span className="choice-action">开始配置 →</span>
                  </div>

                  <div className="choice-card" onClick={startBuilderFromChoice}>
                    <div className="choice-icon">💬</div>
                    <h4>对话引导创建</h4>
                    <p>和 AI 助手对话，描述你的需求。AI 将自动帮你撰写提示词、推荐工具和知识库。</p>
                    <span className="choice-action">开始对话 →</span>
                  </div>
                </div>

                <div className="choice-footer">
                  <span>需要帮助？</span>
                  <a href="#" onClick={(e) => { e.preventDefault(); alert("请联系技术人员：dev@ai-im.local"); }}>
                    联系工作人员，让技术人员为你创建专属 Agent
                  </a>
                </div>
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

                  <label>
                    系统提示词（Prompt）
                    {activeTpl && (
                      <span style={{ marginLeft: 8, color: "#8b8b8b", fontSize: 12, fontWeight: "normal" }}>
                        已填入「{activeTpl.name}」默认 Prompt，可直接修改
                      </span>
                    )}
                  </label>
                  <textarea
                    rows={8}
                    value={form.system_prompt}
                    onChange={(e) => setForm({ ...form, system_prompt: e.target.value })}
                    placeholder={activeTpl ? "" : "请输入让 Agent 扮演的角色和行为指令…"}
                  />

                  <div className="form-row-grid">
                    <div>
                      <label>
                        模型
                        {provider && (
                          <span style={{ marginLeft: 8, color: "#8b8b8b", fontSize: 12, fontWeight: "normal" }}>
                            当前接入：{provider.provider_label}
                          </span>
                        )}
                      </label>
                      <select
                        value={form.model_id}
                        onChange={(e) => setForm({ ...form, model_id: e.target.value })}
                      >
                        {(provider?.models || []).map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.label}
                            {m.id === provider?.current ? "（当前默认）" : ""}
                          </option>
                        ))}
                        {!provider && (
                          <option value="">（模型清单加载中…）</option>
                        )}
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
                      <div className="builder-welcome">
                        <div className="builder-welcome-icon">🤖</div>
                        <h4>你好，我是 Agent Builder</h4>
                        <p>告诉我你想创建一个什么样的 Agent，我会帮你：</p>
                        <ul>
                          <li>撰写合适的系统提示词</li>
                          <li>推荐需要的工具权限</li>
                          <li>建议绑定哪些知识库</li>
                        </ul>
                        <p className="builder-welcome-hint">试试描述你的需求，比如：<br/>"我需要一个客服 Agent，负责处理退款和投诉，语气要专业友好"</p>
                        {builderBusy && <div className="loading-spinner" style={{ marginTop: 16 }} />}
                      </div>
                    ) : (
                      builderMessages.map((m, i) => (
                        <div key={i} className={`builder-message ${m.role}`}>
                          <div className="builder-message-role">{m.role === "assistant" ? "🤖 Builder" : "👤 你"}</div>
                          <div className="builder-message-body">{m.content}</div>
                        </div>
                      ))
                    )}
                    {builderBusy && builderMessages.length > 0 && (
                      <div className="builder-message assistant">
                        <div className="builder-message-role">🤖 Builder</div>
                        <div className="builder-message-body">
                          <div className="loading-spinner" />
                          <span style={{ marginLeft: 8, color: "#94a3b8" }}>正在分析你的需求…</span>
                        </div>
                      </div>
                    )}
                  </div>
                  <div className="builder-input-box">
                    <textarea
                      rows={3}
                      value={builderInput}
                      onChange={(e) => setBuilderInput(e.target.value)}
                      placeholder="描述这个 Agent 的目标、服务对象、风格语气…"
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          sendBuilder();
                        }
                      }}
                    />
                    <div className="builder-input-actions">
                      <button className="btn-primary" onClick={sendBuilder} disabled={builderBusy || !builderInput.trim()}>
                        {builderBusy ? "思考中…" : "发送 →"}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="builder-draft-side">
                  <div className="builder-panel-header">
                    <h4>📋 实时草案</h4>
                    {builderDraft?.ready_to_create ? (
                      <span className="draft-ready-tag">✅ 可创建</span>
                    ) : (
                      <span className="draft-pending-tag">⏳ 待完善</span>
                    )}
                  </div>

                  {builderDraft ? (
                    <>
                      <div className="builder-draft-summary">
                        <div><span>名称</span><strong>{builderDraft.name || "—"}</strong></div>
                        <div><span>目标</span><strong>{builderDraft.goal || "—"}</strong></div>
                        <div><span>服务对象</span><strong>{builderDraft.audience || "—"}</strong></div>
                        <div><span>语气风格</span><strong>{builderDraft.tone || "—"}</strong></div>
                        <div><span>Prompt 预览</span><strong style={{ fontSize: 12, fontFamily: "monospace", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{(builderDraft.system_prompt || "—").slice(0, 120)}{(builderDraft.system_prompt || "").length > 120 ? "…" : ""}</strong></div>
                        {builderDraft.missing_fields.length > 0 && (
                          <div><span>还需确认</span><strong style={{ color: "#eab308" }}>{builderDraft.missing_fields.join("、")}</strong></div>
                        )}
                      </div>

                      {builderSessionId && (
                        <div className="builder-preview-test">
                          <strong>🧪 预览测试</strong>
                          <textarea
                            rows={2}
                            value={previewMessage}
                            onChange={(e) => setPreviewMessage(e.target.value)}
                            placeholder="输入一条测试消息…"
                          />
                          <button className="btn-secondary" onClick={runPreview} disabled={previewing || !previewMessage.trim()}>
                            {previewing ? "生成中…" : "测试一下"}
                          </button>
                          {previewReply && (
                            <div className="builder-preview-output">
                              <span>Agent 回复</span>
                              <pre>{previewReply}</pre>
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="builder-draft-empty">
                      <p>开始对话后，草稿将在这里实时更新</p>
                    </div>
                  )}

                  {error && <div className="form-error">{error}</div>}

                  <div className="builder-footer">
                    <button className="btn-secondary" onClick={() => setMode("custom_choice")}>
                      ← 返回选择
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