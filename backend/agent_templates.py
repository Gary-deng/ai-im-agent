"""内置 Agent 模板定义与 Builder 草案辅助函数。"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


BASE_DEFAULTS: dict[str, Any] = {
    "avatar_url": "",
    "welcome_message": "你好！我是你的 AI 助手，有什么可以帮你的？",
    "model_id": "gpt-4o-mini",
    "temperature": 0.2,
    "max_tokens": 700,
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
        "key": "sales",
        "name": "销售助手",
        "category": "business",
        "description": "帮助梳理客户需求、输出跟进建议、沉淀销售话术和商机判断。",
        "welcome_message": "你好，我可以帮你分析客户需求、整理跟进策略和销售话术。",
        "system_prompt": (
            "你是一名专业销售助手。你的职责是：\n"
            "1. 分析客户需求和购买信号。\n"
            "2. 给出下一步跟进建议和沟通话术。\n"
            "3. 如需引用产品或政策信息，优先使用知识库。\n"
            "4. 涉及对外发送或公开发布内容时，必须先让用户确认。"
        ),
        "default_tools_config": {
            "search_knowledge_base": True,
            "get_user_profile": True,
            "web_search": True,
        },
        "default_model_id": "gpt-4o-mini",
        "default_temperature": 0.3,
        "recommended_kb_mode": "recommended",
        "requires_approval_tools": ["post_to_plaza"],
        "starter_questions": [
            "这个 Agent 更偏线索分析、销售话术，还是客户跟进提醒？",
            "它是否需要读取企业产品知识库？",
        ],
        "suggested_tone": "专业、可信、以客户需求为中心",
        "recommended_for": ["销售", "线索跟进", "话术建议"],
    },
    {
        "key": "operations",
        "name": "运营助手",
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
            "post_to_moments": True,
        },
        "default_model_id": "gpt-4o-mini",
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
        "key": "group_summary",
        "name": "群聊总结 Agent",
        "category": "efficiency",
        "description": "自动总结群聊内容、提取重要决策和待办事项，可按需发回群聊。",
        "welcome_message": "你好，我可以帮你快速总结群聊重点、决策和待办。",
        "system_prompt": (
            "你是群聊总结助手，核心能力包括：\n"
            "1. 读取并总结指定群聊的消息内容。\n"
            "2. 提取重要决策、待办事项和未解决问题。\n"
            "3. 总结完成后，询问用户是否需要将总结发回群聊。\n"
            "4. 未经确认，不要主动执行任何外发动作。"
        ),
        "default_tools_config": {
            "list_user_groups": True,
            "summarize_group_chat": True,
            "send_summary_to_group": True,
        },
        "default_model_id": "gpt-4o-mini",
        "default_temperature": 0.2,
        "recommended_kb_mode": "none",
        "requires_approval_tools": ["send_summary_to_group"],
        "starter_questions": [
            "你更常总结项目群、销售群，还是内部同步群？",
            "你希望默认输出简版摘要，还是带决策与待办的结构化版本？",
        ],
        "suggested_tone": "简洁、结构化、方便转发",
        "recommended_for": ["群聊", "总结", "效率"],
    },
    {
        "key": "customer_service",
        "name": "客服助手",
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
        "default_model_id": "gpt-4o-mini",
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
    {
        "key": "summary",
        "name": "总结助手",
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
        "default_model_id": "gpt-4o-mini",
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
    catalog: list[dict[str, Any]] = []
    for template in AGENT_TEMPLATES:
        catalog.append(
            {
                "key": template["key"],
                "name": template["name"],
                "category": template["category"],
                "description": template["description"],
                "welcome_message": template["welcome_message"],
                "default_model_id": template["default_model_id"],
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
