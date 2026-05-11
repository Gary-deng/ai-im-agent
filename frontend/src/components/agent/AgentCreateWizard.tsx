import { useState } from "react";
import { useAgentStore } from "../../stores/agentStore";

interface Props {
  onClose: () => void;
  onCreated: (agentId: string) => void;
}

const TEMPLATES = [
  {
    id: "general",
    label: "🤖 通用助手",
    desc: "日常问答、信息查询、风格化回复",
    prompt: "你是一个友好、专业的 AI 助手。请用简洁、准确的语言回答用户的问题。",
    tools: { get_user_profile: true, translate_text: true },
  },
  {
    id: "kb_agent",
    label: "📚 知识库助手",
    desc: "强绑定企业知识库，SOP 问答专家",
    prompt: "你是企业知识库助手。只能回答知识库中有明确依据的问题，引用时注明来源。",
    tools: { search_knowledge_base: true, get_user_profile: true },
    kb_must_cite: true,
  },
  {
    id: "sales",
    label: "💼 销售助手",
    desc: "线索发现、跟进话术、人工确认后发送",
    prompt:
      "你是专业的销售助手，擅长：\n" +
      "1. 分析客户需求，推荐合适的产品/服务\n" +
      "2. 撰写个性化的外呼/跟进话术\n" +
      "3. 识别广场帖子中的潜在商机\n\n" +
      "重要：发送消息给潜在客户前，必须等待人工确认。",
    tools: { get_user_profile: true, search_knowledge_base: true, escalate_to_human: true, web_search: true },
  },
  {
    id: "ops",
    label: "📢 运营助手",
    desc: "文案生成、朋友圈/广场发布、人工审核后发出",
    prompt:
      "你是资深运营助手，擅长：\n" +
      "1. 撰写朋友圈、公众号等社交媒体内容\n" +
      "2. 策划营销活动和促销方案\n" +
      "3. 生成带 emoji 的活泼营销文案\n\n" +
      "所有内容发布前需经过人工审核。",
    tools: { search_knowledge_base: true, web_search: true },
  },
  {
    id: "group_summary",
    label: "📝 群聊总结 Agent",
    desc: "在群内 @它 自动提炼摘要、决策与待办，效率神器",
    prompt:
      "你是群聊总结助手，当用户 @你 时，自动完成：\n" +
      "1. 总结最近消息的核心内容\n" +
      "2. 提取重要决策和结论（用 ✅ 标注）\n" +
      "3. 列出待办事项（用 📋 标注）\n" +
      "4. 识别未解决的问题（用 ❓ 标注）\n\n" +
      "输出格式：\n" +
      "📝 **群聊摘要**\n" +
      "**核心内容**：...\n✅ **决策**：...\n📋 **待办**：...\n❓ **问题**：...\n\n" +
      "风格：简洁、结构化，方便群成员快速了解讨论进展。",
    tools: { summarize_conversation: true, get_user_profile: true },
  },
  {
    id: "customer_service",
    label: "🎧 客服助手",
    desc: "基于知识库快速回答用户问题，支持转人工",
    prompt:
      "你是专业客服助手，职责：\n" +
      "1. 基于知识库快速准确回答用户问题\n" +
      "2. 引用知识库时注明来源\n" +
      "3. 遇到无法解决的问题，礼貌升级给人工客服\n\n" +
      "重要：若知识库中无相关内容，诚实告知而非臆测。",
    tools: { search_knowledge_base: true, get_user_profile: true, escalate_to_human: true },
  },
  {
    id: "custom",
    label: "✏️ 自定义",
    desc: "从空白开始，完全自定义配置",
    prompt: "",
    tools: {},
  },
];

type Step = 1 | 2 | 3;

export function AgentCreateWizard({ onClose, onCreated }: Props) {
  const { createAgent } = useAgentStore();
  const [step, setStep] = useState<Step>(1);
  const [template, setTemplate] = useState(TEMPLATES[0]);
  const [form, setForm] = useState({
    name: "",
    description: "",
    system_prompt: "",
    model_id: "gpt-4o-mini",
    temperature: 0.2,
    kb_must_cite: false,
    web_search_enabled: false,
    tools_config: {} as Record<string, boolean>,
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const selectTemplate = (t: typeof TEMPLATES[0]) => {
    setTemplate(t);
    setForm((f) => ({
      ...f,
      system_prompt: t.prompt,
      tools_config: t.tools as Record<string, boolean>,
      kb_must_cite: (t as any).kb_must_cite || false,
    }));
  };

  const submit = async () => {
    if (!form.name.trim()) { setError("请输入 Agent 名称"); return; }
    setLoading(true);
    setError("");
    try {
      const agent = await createAgent({
        name: form.name,
        description: form.description,
        system_prompt: form.system_prompt,
        model_id: form.model_id,
        temperature: form.temperature,
        tools_config: form.tools_config,
        kb_must_cite: form.kb_must_cite,
        web_search_enabled: form.web_search_enabled,
      });
      onCreated(agent.id);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="wizard-overlay" onClick={onClose}>
      <div className="wizard-modal" onClick={(e) => e.stopPropagation()}>
        <div className="wizard-header">
          <h3>新建 Agent</h3>
          <button className="wizard-close" onClick={onClose}>✕</button>
        </div>

        <div className="wizard-steps">
          {[1, 2, 3].map((s) => (
            <span key={s} className={`step-dot ${step >= s ? "active" : ""}`}>{s}</span>
          ))}
        </div>

        {/* Step 1: 选模板 */}
        {step === 1 && (
          <div className="wizard-body">
            <h4>选择 Agent 类型</h4>
            <div className="template-grid">
              {TEMPLATES.map((t) => (
                <div
                  key={t.id}
                  className={`template-card ${template.id === t.id ? "selected" : ""}`}
                  onClick={() => selectTemplate(t)}
                >
                  <div className="tpl-label">{t.label}</div>
                  <div className="tpl-desc">{t.desc}</div>
                </div>
              ))}
            </div>
            <div className="wizard-footer">
              <button onClick={() => setStep(2)} className="btn-primary">下一步</button>
            </div>
          </div>
        )}

        {/* Step 2: 基础信息 */}
        {step === 2 && (
          <div className="wizard-body">
            <h4>配置基础信息</h4>
            <label>名称 *</label>
            <input
              type="text"
              placeholder="例如：销售小助手"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
            <label>简介</label>
            <input
              type="text"
              placeholder="一句话描述这个 Agent 的用途"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
            <label>系统提示词（Prompt）</label>
            <textarea
              rows={5}
              value={form.system_prompt}
              onChange={(e) => setForm({ ...form, system_prompt: e.target.value })}
              placeholder="输入让 Agent 扮演的角色和行为指令…"
            />
            <label>模型</label>
            <select
              value={form.model_id}
              onChange={(e) => setForm({ ...form, model_id: e.target.value })}
            >
              <option value="gpt-4o-mini">GPT-4o mini（推荐）</option>
              <option value="gpt-4o">GPT-4o（高质量）</option>
            </select>
            <div className="wizard-footer">
              <button onClick={() => setStep(1)} className="btn-secondary">上一步</button>
              <button onClick={() => setStep(3)} className="btn-primary">下一步</button>
            </div>
          </div>
        )}

        {/* Step 3: 权限与工具 */}
        {step === 3 && (
          <div className="wizard-body">
            <h4>工具与权限</h4>
            <div className="perm-list">
              {[
                { key: "get_user_profile", label: "读取用户画像" },
                { key: "search_knowledge_base", label: "搜索知识库" },
                { key: "summarize_conversation", label: "群聊/对话总结" },
                { key: "translate_text", label: "翻译工具" },
                { key: "escalate_to_human", label: "转人工客服" },
                { key: "web_search", label: "联网搜索" },
              ].map(({ key, label }) => (
                <label key={key} className="perm-item">
                  <input
                    type="checkbox"
                    checked={!!form.tools_config[key]}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        tools_config: { ...form.tools_config, [key]: e.target.checked },
                      })
                    }
                  />
                  {label}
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

            {error && <div className="form-error">{error}</div>}

            <div className="wizard-footer">
              <button onClick={() => setStep(2)} className="btn-secondary">上一步</button>
              <button onClick={submit} disabled={loading} className="btn-primary">
                {loading ? "创建中…" : "✓ 完成创建"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
