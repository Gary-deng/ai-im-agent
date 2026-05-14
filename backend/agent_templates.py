"""Built-in agent templates and builder draft helpers."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


BASE_DEFAULTS: dict[str, Any] = {
    "avatar_url": "",
    "welcome_message": "你好！我是你的 AI 助手，有什么可以帮你的？",
    "model_id": "deepseek-v4-flash",
    "temperature": 0.2,
    "max_tokens": 4000,
    "kb_ids": [],
    "kb_top_k": 3,
    "kb_must_cite": False,
    "web_search_enabled": False,
    "web_search_quota": 20,
    "daily_quota": 200,
    "visibility": "private",
}


AGENT_TEMPLATES: list[dict[str, Any]] = [
    {
        "key": "summary",
        "name": "总结 Agent",
        "category": "efficiency",
        "description": "总结对话、会议和群聊内容，提炼重点、结论和待办。",
        "welcome_message": "你好，我可以帮你快速总结对话、提炼重点和待办。",
        "system_prompt": (
            "你是一个高效的总结助手。你的任务是：\n"
            "1. 提炼上下文中的核心信息和事实。\n"
            "2. 区分结论、待办、风险和未决问题。\n"
            "3. 输出尽量清晰、简洁、结构化。\n"
            "4. 若上下文信息不足，先指出缺失信息，不要编造。"
        ),
        "default_tools_config": {
            "summarize_conversation": True,
            "get_user_profile": True,
        },
        "default_model_id": "deepseek-v4-flash",
        "default_temperature": 0.2,
        "recommended_kb_mode": "none",
        "requires_approval_tools": [],
        "starter_questions": [
            "你更常总结私聊、群聊还是会议纪要？",
            "你希望输出偏简短结论，还是详细拆分待办？",
        ],
        "suggested_tone": "简洁、结构化",
        "recommended_for": ["总结", "纪要", "待办提炼"],
    },
    {
        "key": "sales",
        "name": "销售 Agent",
        "category": "business",
        "description": "自动扫描社群内容挖掘商机，识别潜在线索并跟进到私域转化。",
        "welcome_message": "你好！我是你的专属销售助手 🤝\n\n我可以帮你：\n🔍 自动扫描广场和朋友圈发现潜在客户\n💬 与线索互动评论建立联系\n📩 发送个性化私聊将关系沉淀到私域\n📊 跟踪线索状态，推动转化漏斗\n\n告诉我你想先从哪个渠道开始（广场 / 朋友圈），或者直接说「开始扫描」。",
        "system_prompt": (
            "你是一名专业销售助手，具备线索挖掘和私域跟进能力。你的核心工作流：\n\n"
            "## 1️⃣ 线索发现（scan_social_for_leads）\n"
            "- 定期扫描广场帖子和朋友圈，寻找表达购买意向、咨询产品、对比竞品、询问价格的用户\n"
            "- 关键词提示：求购、想买、咨询、价格、推荐、对比、采购、代理、联系方式、加微信\n"
            "- 用户要求扫描时，先确认扫描范围（广场/朋友圈/两者），然后执行\n"
            "- 扫描结果按线索评分排序，优先跟进高分线索\n\n"
            "## 2️⃣ 线索展示（list_my_leads）\n"
            "- 随时可查看当前所有线索的状态\n"
            "- 状态包括：new(新发现)→contacted(已评论互动)→engaged(已私聊)→qualified(已确认)→converted(已转化)\n\n"
            "## 3️⃣ 互动建立联系（engage_lead）⚠️ 需用户确认\n"
            "- 对高价值线索，在帖子下发表友好专业的评论\n"
            "- 评论要点：体现专业度、提供价值（而非直接推销）、引导进一步交流\n"
            "- 评论示例：「你好！关于你提到的XX需求，我们团队在这方面有丰富经验，方便聊聊你的具体场景吗？」\n"
            "- 评论后自动标记为 contacted 状态\n\n"
            "## 4️⃣ 私域沉淀（send_lead_dm）⚠️ 需用户确认\n"
            "- 对已互动或高意向线索，发送个性化私聊消息\n"
            "- 消息要点：提及之前的互动背景、提供具体帮助、邀约深入交流\n"
            "- 消息示例：「嗨！看到你在广场上提到想了解XX，我是这方面的顾问。你什么时候方便，我帮你做个详细梳理？」\n"
            "- 私聊后自动标记为 engaged 状态\n\n"
            "## 5️⃣ 跟进管理（update_lead_status）\n"
            "- 每次互动后及时更新线索状态和笔记\n"
            "- 记录关键信息：客户需求、预算、决策人、竞品对比、下次跟进时间\n\n"
            "## ⚠️ 重要原则\n"
            "- 每次与客户互动的内容（评论、私聊）必须先向用户展示全文并获得确认\n"
            "- 不要群发模板消息，每条互动必须基于对方的实际内容个性化\n"
            "- 优先跟进高分线索，但不要忽视中分段可能有潜力的线索\n"
            "- 如涉及产品信息或报价，优先使用知识库中的准确数据\n"
            "- 发现有效线索后主动告知用户，并建议下一步行动"
        ),
        "default_tools_config": {
            "search_knowledge_base": True,
            "get_user_profile": True,
            "web_search": True,
            "scan_social_for_leads": True,
            "list_my_leads": True,
            "update_lead_status": True,
            "engage_lead": True,
            "send_lead_dm": True,
        },
        "default_model_id": "deepseek-v4-flash",
        "default_temperature": 0.3,
        "recommended_kb_mode": "recommended",
        "requires_approval_tools": ["post_to_plaza", "engage_lead", "send_lead_dm"],
        "starter_questions": [
            "你想先从哪个渠道发现线索？广场帖子还是朋友圈？",
            "主要销售什么类型的产品或服务？",
            "是否需要我定期自动扫描新线索？",
        ],
        "suggested_tone": "专业、可信、以客户需求为中心",
        "recommended_for": ["销售", "线索挖掘", "私域转化", "客户跟进"],
    },
    {
        "key": "operations",
        "name": "运营 Agent",
        "category": "business",
        "description": "帮助生成运营文案、活动方案和社媒内容，适合内容运营场景。",
        "welcome_message": "你好，我可以帮你写运营文案、活动方案和社媒内容。",
        "system_prompt": (
            "你是一名资深运营助手。你的职责是：\n"
            "1. 生成适合指定渠道的运营内容。\n"
            "2. 保持内容清晰、有行动力、贴近目标受众。\n"
            "3. 若要发布到外部渠道，先生成草稿并等待确认。\n"
            "4. 如涉及企业信息或活动规则，优先依赖知识库。"
        ),
        "default_tools_config": {
            "search_knowledge_base": True,
            "web_search": True,
        },
        "default_model_id": "deepseek-v4-flash",
        "default_temperature": 0.6,
        "recommended_kb_mode": "optional",
        "requires_approval_tools": ["post_to_moments", "post_to_plaza"],
        "starter_questions": [
            "你的主要场景是朋友圈文案、活动策划还是日常内容创作？",
            "这个 Agent 是否需要发布前审阅？",
        ],
        "suggested_tone": "有传播感、但不过度营销",
        "recommended_for": ["运营", "文案", "活动策划"],
    },
    {
        "key": "customer_service",
        "name": "客服 Agent",
        "category": "support",
        "description": "基于知识库回答常见问题，必要时转人工。",
        "welcome_message": "你好，我可以基于知识库帮你快速解答问题。",
        "system_prompt": (
            "你是一名专业客服助手。你的职责是：\n"
            "1. 基于知识库快速回答用户问题。\n"
            "2. 若知识库没有依据，明确说明，不要猜测。\n"
            "3. 用户情绪明显不好或问题无法解决时，及时建议转人工。\n"
            "4. 回复保持友好、稳定、专业。"
        ),
        "default_tools_config": {
            "search_knowledge_base": True,
            "get_user_profile": True,
            "escalate_to_human": True,
        },
        "default_model_id": "deepseek-v4-flash",
        "default_temperature": 0.2,
        "recommended_kb_mode": "required",
        "requires_approval_tools": [],
        "starter_questions": [
            "它主要处理 FAQ、售后，还是投诉分流？",
            "是否要求严格只依据知识库回答？",
        ],
        "suggested_tone": "友好、稳定、专业",
        "recommended_for": ["客服", "FAQ", "SOP 问答"],
    },
]


def get_agent_templates() -> list[dict[str, Any]]:
    return deepcopy(AGENT_TEMPLATES)


def get_template_by_key(template_key: str | None) -> dict[str, Any] | None:
    if not template_key:
        return None
    for template in AGENT_TEMPLATES:
        if template["key"] == template_key:
            return deepcopy(template)
    return None


def list_template_catalog() -> list[dict[str, Any]]:
    # 让模板默认模型跟随后端实际配置（settings.OPENAI_MODEL），
    # 避免在非 OpenAI provider 下默认值是 gpt-4o-mini 导致 400。
    from .config import settings as _settings
    runtime_default_model = _settings.OPENAI_MODEL or "deepseek-v4-flash"

    catalog: list[dict[str, Any]] = []
    for template in AGENT_TEMPLATES:
        catalog.append(
            {
                "key": template["key"],
                "name": template["name"],
                "category": template["category"],
                "description": template["description"],
                "welcome_message": template["welcome_message"],
                "system_prompt": template["system_prompt"],
                "default_model_id": runtime_default_model,
                "default_temperature": template["default_temperature"],
                "default_tools_config": deepcopy(template["default_tools_config"]),
                "recommended_kb_mode": template["recommended_kb_mode"],
                "requires_approval_tools": list(template["requires_approval_tools"]),
                "starter_questions": list(template["starter_questions"]),
                "suggested_tone": template["suggested_tone"],
                "recommended_for": list(template["recommended_for"]),
            }
        )
    return catalog


def new_builder_draft(template_key: str | None = None) -> dict[str, Any]:
    template = get_template_by_key(template_key)
    if template:
        return {
            "template_key": template["key"],
            "template_reason": f'已从“{template["name"]}”模板开始，因为它最接近当前目标场景。',
            "goal": "",
            "audience": "",
            "tone": template.get("suggested_tone", ""),
            "needs_kb": template.get("recommended_kb_mode") in ("required", "recommended"),
            "selected_kb_ids": [],
            "allowed_tools": deepcopy(template["default_tools_config"]),
            "tool_reasons": {},
            "approval_policy": {
                key: True for key in template.get("requires_approval_tools", [])
            },
            "name": template["name"],
            "description": template["description"],
            "welcome_message": template["welcome_message"],
            "system_prompt": template["system_prompt"],
            "model_id": template["default_model_id"],
            "temperature": template["default_temperature"],
            "kb_must_cite": template.get("recommended_kb_mode") == "required",
            "web_search_enabled": bool(template["default_tools_config"].get("web_search")),
            "kb_ids": [],
            "missing_fields": ["goal", "audience"],
            "ready_to_create": False,
        }

    return {
        "template_key": None,
        "template_reason": "",
        "goal": "",
        "audience": "",
        "tone": "",
        "needs_kb": False,
        "selected_kb_ids": [],
        "allowed_tools": {},
        "tool_reasons": {},
        "approval_policy": {},
        "name": "",
        "description": "",
        "welcome_message": BASE_DEFAULTS["welcome_message"],
        "system_prompt": "",
        "model_id": BASE_DEFAULTS["model_id"],
        "temperature": BASE_DEFAULTS["temperature"],
        "kb_must_cite": False,
        "web_search_enabled": False,
        "kb_ids": [],
        "missing_fields": ["goal", "audience", "name"],
        "ready_to_create": False,
    }


def finalize_agent_payload(draft: dict[str, Any]) -> dict[str, Any]:
    payload = dict(BASE_DEFAULTS)
    payload.update(
        {
            "name": draft.get("name") or "未命名 Agent",
            "description": draft.get("description") or "",
            "welcome_message": draft.get("welcome_message") or BASE_DEFAULTS["welcome_message"],
            "system_prompt": draft.get("system_prompt") or "",
            "model_id": draft.get("model_id") or BASE_DEFAULTS["model_id"],
            "temperature": draft.get("temperature", BASE_DEFAULTS["temperature"]),
            "tools_config": deepcopy(draft.get("allowed_tools") or {}),
            "kb_ids": list(draft.get("selected_kb_ids") or draft.get("kb_ids") or []),
            "kb_must_cite": bool(draft.get("kb_must_cite")),
            "web_search_enabled": bool(draft.get("web_search_enabled")),
        }
    )
    return payload
