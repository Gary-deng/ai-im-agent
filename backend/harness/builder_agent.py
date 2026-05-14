"""Builder agent session state and draft generation helpers."""

from __future__ import annotations

import copy
import uuid
from typing import Any

from ..agent_templates import (
    finalize_agent_payload,
    get_template_by_key,
    list_template_catalog,
    new_builder_draft,
)


AVAILABLE_TOOLS_META: list[dict[str, Any]] = [
    {
        "key": "get_user_profile",
        "label": "读取用户画像",
        "description": "读取语言偏好和沟通风格，用于个性化回复。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["客服", "总结", "销售"],
    },
    {
        "key": "search_knowledge_base",
        "label": "搜索知识库",
        "description": "检索企业知识库中的资料，适合 FAQ、SOP、产品信息问答。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["客服", "销售", "知识助手"],
    },
    {
        "key": "summarize_conversation",
        "label": "总结对话",
        "description": "总结最近对话内容，适合纪要、待办提炼。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["总结", "群聊提炼"],
    },
    {
        "key": "translate_text",
        "label": "翻译文本",
        "description": "将文本翻译成目标语言。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["客服", "跨语种沟通"],
    },
    {
        "key": "web_search",
        "label": "联网搜索",
        "description": "联网查找实时信息，适合补充最新资料。",
        "risk_level": "medium",
        "require_approval": False,
        "recommended_for": ["销售", "运营", "研究"],
    },
    {
        "key": "escalate_to_human",
        "label": "转人工",
        "description": "当问题无法自动解决时转给人工处理。",
        "risk_level": "medium",
        "require_approval": False,
        "recommended_for": ["客服", "投诉分流"],
    },
    {
        "key": "post_to_moments",
        "label": "发布朋友圈",
        "description": "向朋友圈发布内容，属于高风险外发动作。",
        "risk_level": "high",
        "require_approval": True,
        "recommended_for": ["运营"],
    },
    {
        "key": "post_to_plaza",
        "label": "发布广场",
        "description": "向广场发布内容，属于高风险外发动作。",
        "risk_level": "high",
        "require_approval": True,
        "recommended_for": ["销售", "运营"],
    },
    {
        "key": "list_user_groups",
        "label": "列出用户群聊",
        "description": "查看用户所在群聊列表。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["群聊总结"],
    },
    {
        "key": "summarize_group_chat",
        "label": "总结群聊",
        "description": "总结指定群聊最近的消息内容。",
        "risk_level": "low",
        "require_approval": False,
        "recommended_for": ["群聊总结"],
    },
    {
        "key": "send_summary_to_group",
        "label": "发送群聊总结",
        "description": "把总结发回群聊，属于需要人工确认的外发动作。",
        "risk_level": "high",
        "require_approval": True,
        "recommended_for": ["群聊总结"],
    },
]


BUILDER_TOOL_NAMES = {
    "list_agent_templates",
    "list_available_tools",
    "list_user_kbs",
    "draft_agent_profile",
}


class BuilderSessionStore:
    _sessions: dict[str, dict[str, Any]] = {}

    @classmethod
    def create(cls, user_id: str, template_key: str | None = None) -> dict[str, Any]:
        session_id = str(uuid.uuid4())
        draft = new_builder_draft(template_key)
        template = get_template_by_key(template_key)
        messages: list[dict[str, str]] = []

        if template:
            messages.append(
                {
                    "role": "assistant",
                    "content": (
                        f'我们先从“{template["name"]}”模板开始。'
                        "我会继续帮你补齐目标用户、知识库和工具权限，最后生成一份可编辑草案。"
                    ),
                }
            )
        else:
            messages.append(
                {
                    "role": "assistant",
                    "content": (
                        "我会帮你把想法整理成一份 Agent 草案。"
                        "先告诉我，这个 Agent 主要要解决什么问题，它是给谁用的？"
                    ),
                }
            )

        record = {
            "builder_session_id": session_id,
            "user_id": user_id,
            "template_key": template_key,
            "messages": messages,
            "draft": draft,
        }
        cls._sessions[session_id] = record
        return copy.deepcopy(record)

    @classmethod
    def get(cls, session_id: str) -> dict[str, Any] | None:
        record = cls._sessions.get(session_id)
        return copy.deepcopy(record) if record else None

    @classmethod
    def update(
        cls,
        session_id: str,
        *,
        draft: dict[str, Any],
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        current = cls._sessions[session_id]
        current["draft"] = copy.deepcopy(draft)
        current["messages"] = copy.deepcopy(messages)
        return copy.deepcopy(current)


def get_builder_agent_config() -> dict[str, Any]:
    return {
        "id": "system-builder-agent",
        "name": "Agent Builder",
        "description": "帮助用户通过对话整理需求并生成 Agent 草案。",
        "system_prompt": "",
        "model_id": "deepseek-v4-flash",
        "temperature": 0.2,
        "max_tokens": 4000,
        "tools_config": {
            "builder_list_agent_templates": True,
            "builder_list_available_tools": True,
            "builder_list_user_kbs": True,
            "builder_draft_agent_profile": True,
        },
        "kb_ids": [],
        "is_builder_agent": True,
    }


def get_available_tools_meta() -> list[dict[str, Any]]:
    return copy.deepcopy(AVAILABLE_TOOLS_META)


def _tool_meta(tool_key: str) -> dict[str, Any] | None:
    for item in AVAILABLE_TOOLS_META:
        if item["key"] == tool_key:
            return item
    return None


def _recommend_template(msg: str, lower_msg: str) -> str | None:
    """仅当用户需求与模板高度匹配时才推荐，避免误匹配。"""
    scores: dict[str, int] = {}
    # customer_service: 客服、投诉、SOP、FAQ
    if "客服" in msg or "投诉" in msg or "退款" in msg:
        scores["customer_service"] = scores.get("customer_service", 0) + 2
    if "sop" in lower_msg or "faq" in lower_msg:
        scores["customer_service"] = scores.get("customer_service", 0) + 1
    # sales: 销售、线索、客户跟进
    if "销售" in msg or "线索" in msg:
        scores["sales"] = scores.get("sales", 0) + 2
    if "客户" in msg and "客服" not in msg:
        scores["sales"] = scores.get("sales", 0) + 1
    # operations: 运营、文案、活动、发朋友圈/广场
    if "运营" in msg or "文案" in msg:
        scores["operations"] = scores.get("operations", 0) + 2
    if "活动" in msg or "发圈" in msg or "发朋友圈" in msg or "发广场" in msg:
        scores["operations"] = scores.get("operations", 0) + 1
    # summary: 总结、纪要、待办、群聊总结
    if "总结" in msg or "纪要" in msg:
        scores["summary"] = scores.get("summary", 0) + 2
    if "待办" in msg:
        scores["summary"] = scores.get("summary", 0) + 1

    # 只推荐得分 ≥2 的模板，避免弱匹配
    best = max(scores, key=scores.get) if scores else None
    if best and scores[best] >= 2:
        return best
    return None


def _ensure_tool_reason(
    draft: dict[str, Any],
    tool_key: str,
    reason: str,
    *,
    require_approval: bool | None = None,
) -> None:
    draft.setdefault("allowed_tools", {})
    draft.setdefault("tool_reasons", {})
    draft.setdefault("approval_policy", {})
    draft["allowed_tools"][tool_key] = True
    draft["tool_reasons"][tool_key] = reason
    meta = _tool_meta(tool_key)
    should_approve = require_approval if require_approval is not None else bool(meta and meta.get("require_approval"))
    if should_approve:
        draft["approval_policy"][tool_key] = True


def draft_agent_profile(
    current_draft: dict[str, Any] | None,
    latest_user_message: str,
    template_key: str | None = None,
    selected_kb_ids: list[str] | None = None,
) -> dict[str, Any]:
    draft = copy.deepcopy(current_draft or new_builder_draft(template_key))
    msg = (latest_user_message or "").strip()
    lower_msg = msg.lower()

    if template_key and not draft.get("template_key"):
        template = get_template_by_key(template_key)
        if template:
            draft.update(new_builder_draft(template_key))
    elif not draft.get("template_key"):
        inferred_template_key = _recommend_template(msg, lower_msg)
        if inferred_template_key:
            template = get_template_by_key(inferred_template_key)
            if template:
                draft["template_key"] = inferred_template_key
                draft["template_reason"] = (
                    f'根据你的需求，我推荐从“{template["name"]}”模板开始，'
                    "因为它和当前场景最接近，后续在这个基础上细化会更稳。"
                )

    if msg and not draft.get("goal"):
        draft["goal"] = msg

    if not draft.get("name"):
        template = get_template_by_key(draft.get("template_key"))
        if template:
            draft["name"] = template["name"]
        elif "客服" in msg or "support" in lower_msg:
            draft["name"] = "客服 Agent"
        elif "销售" in msg or "客户" in msg:
            draft["name"] = "销售 Agent"
        elif "运营" in msg or "文案" in msg:
            draft["name"] = "运营 Agent"
        elif "总结" in msg or "纪要" in msg:
            draft["name"] = "总结 Agent"
        else:
            draft["name"] = "自定义 Agent"

    if not draft.get("description") and msg:
        draft["description"] = msg[:80]

    if draft.get("template_key") and not draft.get("template_reason"):
        template = get_template_by_key(draft.get("template_key"))
        if template:
            draft["template_reason"] = (
                f'当前选择“{template["name"]}”模板作为起点，'
                "因为它已经覆盖了这类场景的基础提示词和默认工具。"
            )

    if not draft.get("audience"):
        if "客户" in msg:
            draft["audience"] = "面向客户或潜在客户"
        elif "团队" in msg or "内部" in msg:
            draft["audience"] = "面向内部团队"

    if not draft.get("tone"):
        if "专业" in msg:
            draft["tone"] = "专业"
        elif "活泼" in msg or "轻松" in msg:
            draft["tone"] = "轻松"

    if "知识库" in msg or "sop" in lower_msg or "faq" in lower_msg:
        draft["needs_kb"] = True
        _ensure_tool_reason(
            draft,
            "search_knowledge_base",
            "已建议开启“搜索知识库”，因为你的需求涉及 SOP、FAQ 或企业内部知识，适合基于知识库稳定回答。",
        )

    if "联网" in msg or "实时" in msg or "最新" in msg:
        draft["web_search_enabled"] = True
        _ensure_tool_reason(
            draft,
            "web_search",
            "已建议开启“联网搜索”，因为你提到了实时或最新信息，这类问题需要补充外部信息源。",
        )

    if "转人工" in msg or "投诉" in msg:
        _ensure_tool_reason(
            draft,
            "escalate_to_human",
            "已建议开启“转人工”，因为你的场景可能出现投诉、异常或超出 Agent 能力范围的问题，需要保留人工兜底。",
        )

    if "朋友圈" in msg:
        _ensure_tool_reason(
            draft,
            "post_to_moments",
            "已建议开启“发布朋友圈”，因为你明确提到了对外发布动作。这类工具风险较高，默认会保留人工确认。",
        )
    if "广场" in msg:
        _ensure_tool_reason(
            draft,
            "post_to_plaza",
            "已建议开启“发布广场”，因为你明确提到了公开发布内容。这类工具风险较高，默认会保留人工确认。",
        )
    if "群聊" in msg and ("发送" in msg or "总结" in msg):
        _ensure_tool_reason(
            draft,
            "send_summary_to_group",
            "已建议开启“发送群聊总结”，因为你希望把结果回发到群聊。这属于外发动作，默认建议人工确认后再执行。",
        )

    if selected_kb_ids:
        draft["selected_kb_ids"] = list(selected_kb_ids)
        draft["kb_ids"] = list(selected_kb_ids)

    if draft.get("needs_kb") and draft.get("selected_kb_ids"):
        if "search_knowledge_base" not in draft["allowed_tools"]:
            _ensure_tool_reason(
                draft,
                "search_knowledge_base",
                "已保持“搜索知识库”开启，因为你已经选择了知识库，Agent 需要能检索这些内容。",
            )

    draft.setdefault("tool_reasons", {})
    draft.setdefault("approval_policy", {})
    for tool_key, enabled in list((draft.get("allowed_tools") or {}).items()):
        if not enabled:
            draft["tool_reasons"].pop(tool_key, None)
            draft["approval_policy"].pop(tool_key, None)
            continue
        if tool_key not in draft["tool_reasons"]:
            meta = _tool_meta(tool_key)
            if meta:
                draft["tool_reasons"][tool_key] = f'已保留“{meta["label"]}”，因为它符合当前模板或场景的默认能力配置。'
        meta = _tool_meta(tool_key)
        if meta and meta.get("require_approval"):
            draft["approval_policy"][tool_key] = True

    template = get_template_by_key(draft.get("template_key"))
    if template and not draft.get("system_prompt"):
        draft["system_prompt"] = template["system_prompt"]
        draft["welcome_message"] = template["welcome_message"]

    if not draft.get("system_prompt") and draft.get("goal"):
        tone = draft.get("tone") or "专业"
        audience = draft.get("audience") or "目标用户"
        draft["system_prompt"] = (
            f"你是一个专门服务于{audience}的 AI Agent。\n"
            f"核心任务：{draft['goal']}。\n"
            f"回复风格：{tone}。\n"
            "优先给出明确、可执行的结果；信息不足时先澄清，不要编造。"
        )

    if not draft.get("welcome_message"):
        draft["welcome_message"] = "你好，我已经准备好帮助你了。"

    if draft.get("needs_kb") and not draft.get("selected_kb_ids"):
        draft["kb_must_cite"] = True

    missing_fields: list[str] = []
    if not draft.get("goal"):
        missing_fields.append("goal")
    if not draft.get("audience"):
        missing_fields.append("audience")
    if draft.get("needs_kb") and not draft.get("selected_kb_ids"):
        missing_fields.append("selected_kb_ids")
    if not draft.get("name"):
        missing_fields.append("name")

    draft["missing_fields"] = missing_fields
    draft["ready_to_create"] = len(missing_fields) == 0 and bool(draft.get("system_prompt"))
    return draft


def generate_builder_reply(draft: dict[str, Any], latest_user_message: str) -> str:
    if not draft.get("goal"):
        return "先告诉我，这个 Agent 最核心的任务是什么。比如是总结沟通、回答 SOP，还是生成运营文案。"
    if not draft.get("audience"):
        return "这类 Agent 主要服务谁？是你自己、你的团队，还是直接面向客户？"
    if draft.get("needs_kb") and not draft.get("selected_kb_ids"):
        return "我判断它需要绑定知识库。接下来请从右侧选择要绑定的知识库，这样我能把草案补完整。"
    if draft.get("ready_to_create"):
        return (
            "草案已经基本完整了。你可以先在右侧检查名称、提示词、权限理由和审批策略，"
            "也可以先做一次预览测试，再确认创建。"
        )
    return "我已经更新了草案。你可以继续补充场景、语气、知识库和权限要求，我会继续收敛。"


def serialize_builder_session(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "builder_session_id": record["builder_session_id"],
        "template_key": record.get("template_key"),
        "messages": copy.deepcopy(record["messages"]),
        "draft": copy.deepcopy(record["draft"]),
        "agent_payload": finalize_agent_payload(record["draft"]),
    }


async def list_agent_templates() -> list[dict[str, Any]]:
    return list_template_catalog()


async def list_available_tools() -> list[dict[str, Any]]:
    return get_available_tools_meta()
