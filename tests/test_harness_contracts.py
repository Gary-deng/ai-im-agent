"""Harness 契约测试

锁定两条核心契约，避免回归：
1. agent_templates.py 里每个模板的 default_tools_config 勾选的工具，
   都必须能被 assemble_tools() 真正注入到 LLM tool schema。
2. 按工具签名/builder 标记选出的 skills，必须真正出现在 system prompt 末尾。
"""

from __future__ import annotations

import pytest

from backend.agent_templates import AGENT_TEMPLATES
from backend.harness.builder_agent import get_builder_agent_config
from backend.harness.tool_assembler import assemble_tools, build_system_prompt
from backend.harness.skill_loader import render_skill_section, select_skills_for


# 知识库类工具会有 kb_ids fallback，所以即使权限未命中也能注入。
# 但这条 fallback 路径不应掩盖"模板声明工具应能直接命中"的契约——
# 因此本测试要求每个工具都能在不依赖 kb_ids 的情况下被 assemble。


@pytest.mark.parametrize("template", AGENT_TEMPLATES, ids=lambda t: t["key"])
def test_template_tools_all_assemble(template: dict) -> None:
    """模板里声明的每个工具，必须都能进入 LLM 的 tool schema。"""
    agent_cfg = {
        "id": f"test-{template['key']}",
        "name": template["name"],
        "system_prompt": template["system_prompt"],
        "model_id": template["default_model_id"],
        "temperature": template["default_temperature"],
        "tools_config": dict(template["default_tools_config"]),
        "kb_ids": [],
    }
    assembled = assemble_tools(agent_cfg)
    assembled_names = {t["function"]["name"] for t in assembled}

    expected_tools = set(template["default_tools_config"].keys())
    missing = expected_tools - assembled_names
    assert not missing, (
        f"模板 {template['key']} 声明的工具未被 assemble: {missing}. "
        f"实际拿到: {assembled_names}"
    )


def test_legacy_permission_aliases_backward_compatible() -> None:
    """历史数据里 tools_config 用旧 permission_key 也应继续生效。"""
    agent_cfg = {
        "tools_config": {
            "read_user_profile": True,
            "read_knowledge_base": True,
            "summarize": True,
            "translate": True,
        },
        "kb_ids": [],
    }
    names = {t["function"]["name"] for t in assemble_tools(agent_cfg)}
    assert {"get_user_profile", "search_knowledge_base", "summarize_conversation", "translate_text"} <= names


def test_kb_fallback_still_works() -> None:
    """绑定 kb_ids 时即使没勾 search_knowledge_base 也应被自动注入。"""
    agent_cfg = {
        "tools_config": {},
        "kb_ids": ["kb-1"],
        "kb_top_k": 3,
    }
    names = {t["function"]["name"] for t in assemble_tools(agent_cfg)}
    assert "search_knowledge_base" in names


def test_builder_agent_only_sees_builder_tools() -> None:
    """builder agent 的工具集仅含 4 个 builder 工具，不能误开普通工具。"""
    cfg = get_builder_agent_config()
    names = {t["function"]["name"] for t in assemble_tools(cfg)}
    assert names == {
        "list_agent_templates",
        "list_available_tools",
        "list_user_kbs",
        "draft_agent_profile",
    }


# ── Skills 注入契约 ────────────────────────────────────────────────────────────


def test_default_skills_for_plain_agent() -> None:
    """普通 Agent 默认带 reply_suggestion + safety_check。"""
    cfg = {"tools_config": {"web_search": True}}
    assert select_skills_for(cfg) == ["reply_suggestion", "safety_check"]


def test_customer_service_skill_appended_when_escalation_enabled() -> None:
    cfg = {"tools_config": {"escalate_to_human": True}}
    skills = select_skills_for(cfg)
    assert "customer_service" in skills


def test_translation_skill_appended_when_translate_enabled() -> None:
    cfg = {"tools_config": {"translate_text": True}}
    assert "translation" in select_skills_for(cfg)
    # 旧 key 也兼容
    cfg_legacy = {"tools_config": {"translate": True}}
    assert "translation" in select_skills_for(cfg_legacy)


def test_builder_agent_uses_agent_builder_skill_only() -> None:
    cfg = {"is_builder_agent": True, "tools_config": {}}
    assert select_skills_for(cfg) == ["agent_builder"]


def test_skill_section_actually_lands_in_system_prompt() -> None:
    """渲染出的 SKILL 段落必须真的出现在 build_system_prompt 末尾。"""
    cfg = {
        "system_prompt": "你是客服助手。",
        "tools_config": {"escalate_to_human": True},
        "kb_ids": [],
    }
    prompt = build_system_prompt(cfg)
    assert "你是客服助手。" in prompt
    assert "【行为准则" in prompt, "skill section 应该被注入"
    assert "客服处理" in prompt, "escalate_to_human 应该触发 customer_service skill"
    assert "回复建议" in prompt, "默认 reply_suggestion skill 应该存在"
    assert "安全与合规" in prompt, "默认 safety_check skill 应该存在"


def test_skill_section_for_each_template() -> None:
    """4 个内置模板的 system prompt 都应包含「行为准则」段落。"""
    for template in AGENT_TEMPLATES:
        cfg = {
            "system_prompt": template["system_prompt"],
            "tools_config": dict(template["default_tools_config"]),
            "kb_ids": [],
        }
        prompt = build_system_prompt(cfg)
        assert "【行为准则" in prompt, f"模板 {template['key']} 未注入 skill 段落"


def test_render_skill_section_empty_when_skills_missing(monkeypatch) -> None:
    """如果 SKILL.md 文件全部不存在，render_skill_section 应该返回空串，不爆炸。"""
    from backend.harness import skill_loader as sl

    monkeypatch.setattr(sl.skill_loader, "load_skill_body", lambda name: None)
    assert render_skill_section({"tools_config": {"escalate_to_human": True}}) == ""
