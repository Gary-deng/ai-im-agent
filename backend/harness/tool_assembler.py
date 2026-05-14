"""根据 Agent 配置，动态组装该 Agent 的工具集（OpenAI function call 格式）。"""

from .tool_registry import _REGISTRY, ToolSpec
from .builder_agent import BUILDER_TOOL_NAMES
from .skill_loader import render_skill_section


# v5.2 之前曾经使用与 tool name 不一致的 permission_key（例如 read_user_profile），
# 已统一为 tool name。这里保留映射用于兼容历史 agents.tools_config 数据。
_LEGACY_PERMISSION_ALIASES = {
    "read_user_profile": "get_user_profile",
    "read_knowledge_base": "search_knowledge_base",
    "summarize": "summarize_conversation",
    "translate": "translate_text",
}


def _resolve_permission(tools_config: dict, permission_key: str) -> bool:
    """优先按当前 permission_key 命中；否则尝试旧字段名，向后兼容。"""
    if tools_config.get(permission_key):
        return True
    for old_key, new_key in _LEGACY_PERMISSION_ALIASES.items():
        if new_key == permission_key and tools_config.get(old_key):
            return True
    return False


def assemble_tools(agent_cfg: dict) -> list[dict]:
    """
    agent_cfg: agents 表中的一行，工具权限存在 tools_config（dict）中。

    返回 OpenAI tool schemas 列表。
    """
    tools_config: dict = agent_cfg.get("tools_config") or {}
    assembled: list[dict] = []
    is_builder_agent = bool(agent_cfg.get("is_builder_agent"))

    for tool_name, spec in _REGISTRY.items():
        if is_builder_agent and spec.name not in BUILDER_TOOL_NAMES:
            continue
        if not _resolve_permission(tools_config, spec.permission_key):
            continue
        assembled.append({
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        })

    # 如果 Agent 绑定了知识库，动态注入 search_knowledge_base（即使未在 tools_config 中勾选）
    kb_ids: list = agent_cfg.get("kb_ids") or []
    if (not is_builder_agent) and kb_ids and "search_knowledge_base" not in [t["function"]["name"] for t in assembled]:
        top_k = agent_cfg.get("kb_top_k", 3)
        assembled.append({
            "type": "function",
            "function": {
                "name": "search_knowledge_base",
                "description": (
                    f"在绑定的知识库中检索相关信息（top_k={top_k}）。"
                    "当问题涉及业务知识或专业内容时必须调用。"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "检索关键词或问题"}},
                    "required": ["query"],
                },
            },
        })

    return assembled


def build_system_prompt(agent_cfg: dict) -> str:
    """将 Agent 配置中的各项规则拼接进 system prompt。"""
    if agent_cfg.get("is_builder_agent"):
        return (
            "你是 Agent Builder，负责帮助用户把模糊需求整理成可创建的 Agent 草案。\n"
            "你的工作规则：\n"
            "1. 先澄清任务目标、服务对象、语气风格、知识库需求和权限边界。\n"
            "2. 如果用户需求明确匹配现有模板（客服/销售/运营/总结），可以推荐该模板作为起点；"
            "如果不匹配任何模板，直接从零定制，为当前需求生成专属的 system prompt 和工具建议，"
            "不要勉强套用不合适的模板。\n"
            "3. 工具权限遵循最小权限原则，高风险外发能力默认保守。\n"
            "4. 你的产物必须是结构化 Agent 草案，而不是只写一段 prompt。\n"
            "5. 不要直接替用户创建正式 Agent，只能生成草案并提示用户确认。\n"
            "6. 信息不足时继续追问，不要过早宣称已完成。"
        )

    parts: list[str] = []

    base_prompt = (agent_cfg.get("system_prompt") or "").strip()
    if base_prompt:
        parts.append(base_prompt)
    else:
        parts.append("你是一个智能 IM 助手，可以帮助用户解答问题、完成任务。请用简洁专业的语言回复。")

    kb_ids = agent_cfg.get("kb_ids") or []
    if kb_ids:
        if agent_cfg.get("kb_must_cite"):
            parts.append(
                "\n【知识库引用规则】\n"
                "- 你只能回答知识库中有依据的内容。\n"
                "- 若检索结果无相关信息，请直接告知用户：「根据现有知识库，我暂时没有找到相关信息。」\n"
                "- 回答末尾注明引用来源（文档名 + 块序号）。"
            )
        else:
            parts.append(
                "\n【知识库使用规则】\n"
                "- 回答涉及业务知识时，优先调用 search_knowledge_base 工具。\n"
                "- 如果知识库无结果，可结合通用知识回答，但请注明信息可能不完整。"
            )

    if agent_cfg.get("web_search_enabled"):
        quota = agent_cfg.get("web_search_quota", 20)
        parts.append(
            f"\n【联网搜索规则】\n"
            f"- 仅当知识库无法回答实时信息时，调用 web_search 工具。\n"
            f"- 每日搜索配额：{quota} 次，请合理使用。"
        )

    # 按当前 Agent 的工具签名/builder 标记，按需注入 SKILL.md 行为准则
    skill_section = render_skill_section(agent_cfg)
    if skill_section:
        parts.append("\n" + skill_section)

    return "\n".join(parts)