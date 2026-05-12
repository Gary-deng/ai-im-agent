"""全局工具注册表：启动时注册所有可用工具，运行时按 Agent 权限动态筛选。"""

from dataclasses import dataclass
from typing import Any, Callable, Awaitable


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict
    handler: Callable[..., Awaitable[Any]]
    permission_key: str         # 对应 agents.tools_config 中的 key
    require_approval: bool = False  # True = 需要人工确认才执行


_REGISTRY: dict[str, ToolSpec] = {}


def register_tool(spec: ToolSpec) -> None:
    _REGISTRY[spec.name] = spec


def get_tool(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)


def list_tools() -> list[ToolSpec]:
    return list(_REGISTRY.values())


def _register_builtin_tools() -> None:
    """注册所有内置工具（在模块首次导入时执行）。"""
    from ..tools.knowledge_tools import search_knowledge_base
    from ..tools.memory_tools import get_user_profile
    from ..tools.summary_tools import summarize_conversation
    from ..tools.translation_tools import translate_text
    from ..tools.escalation_tools import escalate_to_human

    # 普通工具：permission_key 与 tool name 保持一致，让模板里 default_tools_config
    # 直接按 tool name 勾选即可命中（builder 工具仍用 builder_ 前缀做权限命名空间）。
    register_tool(ToolSpec(
        name="get_user_profile",
        description="获取用户的语言偏好和沟通风格，以便个性化回复。",
        parameters={
            "type": "object",
            "properties": {"user_id": {"type": "string", "description": "用户 ID"}},
            "required": ["user_id"],
        },
        handler=get_user_profile,
        permission_key="get_user_profile",
    ))

    register_tool(ToolSpec(
        name="search_knowledge_base",
        description="在知识库中检索相关信息，回答业务知识类问题时必须调用。",
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "检索关键词或问题"}},
            "required": ["query"],
        },
        handler=search_knowledge_base,
        permission_key="search_knowledge_base",
    ))

    register_tool(ToolSpec(
        name="summarize_conversation",
        description="总结最近的对话内容，生成摘要或日报。",
        parameters={
            "type": "object",
            "properties": {"session_id": {"type": "string", "description": "会话 ID"}},
            "required": ["session_id"],
        },
        handler=summarize_conversation,
        permission_key="summarize_conversation",
    ))

    register_tool(ToolSpec(
        name="translate_text",
        description="将文本翻译为指定语言。",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "待翻译文本"},
                "target_lang": {"type": "string", "description": "目标语言，如 en、zh、ja"},
            },
            "required": ["text", "target_lang"],
        },
        handler=translate_text,
        permission_key="translate_text",
    ))

    from ..tools.web_search_tool import web_search
    register_tool(ToolSpec(
        name="web_search",
        description="在互联网上搜索实时信息，当知识库无法回答时调用。",
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "搜索关键词"}},
            "required": ["query"],
        },
        handler=web_search,
        permission_key="web_search",
    ))

    register_tool(ToolSpec(
        name="escalate_to_human",
        description="创建人工客服工单，将问题升级给真人处理。",
        parameters={
            "type": "object",
            "properties": {
                "session_id": {"type": "string"},
                "user_id": {"type": "string"},
                "reason": {"type": "string", "description": "升级原因"},
            },
            "required": ["session_id", "user_id", "reason"],
        },
        handler=escalate_to_human,
        permission_key="escalate_to_human",
    ))

    # ── 群聊工具 ─────────────────────────────────────────────────────────────
    from ..tools.group_tools import list_user_groups, summarize_group_chat

    async def _list_groups_handler(user_id: str) -> list:
        return await list_user_groups(user_id)

    register_tool(ToolSpec(
        name="list_user_groups",
        description="列出当前用户所在的所有群聊（id、名称、成员数）。当用户想总结某个群但未指定时先调用此工具展示列表。",
        parameters={
            "type": "object",
            "properties": {
                "user_id": {"type": "string", "description": "当前用户 ID"},
            },
            "required": ["user_id"],
        },
        handler=_list_groups_handler,
        permission_key="list_user_groups",
    ))

    register_tool(ToolSpec(
        name="summarize_group_chat",
        description="读取指定群聊的最近消息并生成结构化总结（核心内容、决策事项、待办事项、待解决问题）。",
        parameters={
            "type": "object",
            "properties": {
                "group_id": {"type": "string", "description": "群组 ID"},
                "limit": {"type": "integer", "description": "读取消息条数，默认 50", "default": 50},
            },
            "required": ["group_id"],
        },
        handler=summarize_group_chat,
        permission_key="summarize_group_chat",
    ))

    from ..tools.social_tools import send_summary_to_group

    register_tool(ToolSpec(
        name="send_summary_to_group",
        description="将生成的总结内容发送到指定群聊，需要用户确认后才执行。",
        parameters={
            "type": "object",
            "properties": {
                "group_id": {"type": "string", "description": "目标群组 ID"},
                "summary": {"type": "string", "description": "要发送的总结内容"},
                "user_id": {"type": "string", "description": "发送人 ID"},
            },
            "required": ["group_id", "summary", "user_id"],
        },
        handler=send_summary_to_group,
        permission_key="send_summary_to_group",
        require_approval=True,
    ))

    # ── 社交发帖工具 ──────────────────────────────────────────────────────────
    from ..tools.social_tools import post_to_moments, post_to_plaza

    register_tool(ToolSpec(
        name="post_to_moments",
        description="将文案发布到朋友圈（Moments）。必须先向用户展示文案内容，获得确认后才能调用此工具。",
        parameters={
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "要发布的朋友圈文案内容"},
                "user_id": {"type": "string", "description": "发布人用户 ID"},
            },
            "required": ["content", "user_id"],
        },
        handler=post_to_moments,
        permission_key="post_to_moments",
        require_approval=True,
    ))

    register_tool(ToolSpec(
        name="post_to_plaza",
        description="将内容发布到广场（Plaza 信息流）。必须先向用户展示标题和内容，获得确认后才能调用此工具。",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "帖子标题"},
                "content": {"type": "string", "description": "帖子正文"},
                "category": {"type": "string", "description": "分类，如：产品、技术、营销、运营", "default": "其他"},
                "user_id": {"type": "string", "description": "发布人用户 ID"},
            },
            "required": ["content", "user_id"],
        },
        handler=post_to_plaza,
        permission_key="post_to_plaza",
        require_approval=True,
    ))

    from ..harness.builder_agent import (
        list_agent_templates as _list_agent_templates,
        list_available_tools as _list_available_tools,
    )
    from ..memory.kb_store import KbStore

    async def _list_user_kbs_handler(user_id: str) -> list:
        return await KbStore.list_kbs(user_id)

    async def _draft_agent_profile_handler(
        current_draft: dict,
        latest_user_message: str,
        template_key: str | None = None,
        selected_kb_ids: list[str] | None = None,
    ) -> dict:
        from ..harness.builder_agent import draft_agent_profile

        return draft_agent_profile(
            current_draft=current_draft,
            latest_user_message=latest_user_message,
            template_key=template_key,
            selected_kb_ids=selected_kb_ids,
        )

    register_tool(ToolSpec(
        name="list_agent_templates",
        description="列出系统内置的 Agent 模板，用于选择一个接近的起点。",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
        },
        handler=_list_agent_templates,
        permission_key="builder_list_agent_templates",
    ))

    register_tool(ToolSpec(
        name="list_available_tools",
        description="列出当前系统支持的可配置工具及其风险等级和适用场景。",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
        },
        handler=_list_available_tools,
        permission_key="builder_list_available_tools",
    ))

    register_tool(ToolSpec(
        name="list_user_kbs",
        description="列出当前用户可绑定的知识库。",
        parameters={
            "type": "object",
            "properties": {"user_id": {"type": "string", "description": "当前用户 ID"}},
            "required": ["user_id"],
        },
        handler=_list_user_kbs_handler,
        permission_key="builder_list_user_kbs",
    ))

    register_tool(ToolSpec(
        name="draft_agent_profile",
        description="根据用户需求和模板偏好生成结构化 Agent 草案。",
        parameters={
            "type": "object",
            "properties": {
                "current_draft": {"type": "object", "description": "当前草案对象"},
                "latest_user_message": {"type": "string", "description": "用户最新输入"},
                "template_key": {"type": "string", "description": "模板 key"},
                "selected_kb_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "用户选择的知识库 ID 列表",
                },
            },
            "required": ["current_draft", "latest_user_message"],
        },
        handler=_draft_agent_profile_handler,
        permission_key="builder_draft_agent_profile",
    ))


_register_builtin_tools()
