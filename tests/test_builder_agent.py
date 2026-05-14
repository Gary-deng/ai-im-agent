import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from backend.agent_templates import finalize_agent_payload, list_template_catalog
from backend.auth.dependencies import get_current_user_id
from backend.harness.builder_agent import (
    BuilderSessionStore,
    BUILDER_TOOL_NAMES,
    draft_agent_profile,
)
from backend.harness.tool_assembler import assemble_tools
from backend.main import app
from backend.memory.db import init_db


app.dependency_overrides[get_current_user_id] = lambda: "builder-user-1"
client = TestClient(app)


def setup_module():
    import asyncio

    asyncio.run(init_db())


def test_template_catalog_has_expected_shape():
    templates = list_template_catalog()
    assert len(templates) >= 4
    assert all("key" in item for item in templates)
    assert all("default_tools_config" in item for item in templates)


def test_builder_session_create_has_initial_draft():
    session = BuilderSessionStore.create("builder-user-1", "sales")
    assert session["builder_session_id"]
    assert session["draft"]["template_key"] == "sales"
    assert session["draft"]["name"]
    assert session["messages"]


def test_draft_agent_profile_keeps_missing_fields_when_incomplete():
    draft = draft_agent_profile(
        current_draft=None,
        latest_user_message="我想做一个公司 SOP 问答助手",
        template_key="customer_service",
        selected_kb_ids=[],
    )
    assert draft["goal"]
    assert draft["needs_kb"] is True
    assert "selected_kb_ids" in draft["missing_fields"]
    assert draft["ready_to_create"] is False


def test_draft_agent_profile_ready_when_kb_selected():
    base = draft_agent_profile(
        current_draft=None,
        latest_user_message="我想做一个公司 SOP 问答助手",
        template_key="customer_service",
        selected_kb_ids=[],
    )
    ready = draft_agent_profile(
        current_draft={**base, "audience": "内部团队"},
        latest_user_message="给内部团队用，严格依据知识库回答",
        template_key="customer_service",
        selected_kb_ids=["kb-1"],
    )
    assert ready["selected_kb_ids"] == ["kb-1"]
    assert ready["ready_to_create"] is True


def test_draft_agent_profile_sets_template_and_tool_reasons():
    draft = draft_agent_profile(
        current_draft=None,
        latest_user_message="我想做一个公司 SOP 问答助手，最好能转人工处理投诉，并支持最新政策查询",
        template_key=None,
        selected_kb_ids=["kb-1"],
    )
    assert draft["template_key"] == "customer_service"
    assert draft["template_reason"]
    assert "search_knowledge_base" in draft["tool_reasons"]
    assert "escalate_to_human" in draft["tool_reasons"]
    assert "web_search" in draft["tool_reasons"]


def test_builder_agent_only_gets_whitelisted_tools():
    tools = assemble_tools(
        {
            "is_builder_agent": True,
            "tools_config": {
                "builder_list_agent_templates": True,
                "builder_list_available_tools": True,
                "builder_list_user_kbs": True,
                "builder_draft_agent_profile": True,
                "post_to_plaza": True,
            },
        }
    )
    tool_names = {tool["function"]["name"] for tool in tools}
    assert tool_names == BUILDER_TOOL_NAMES
    assert "post_to_plaza" not in tool_names


def test_finalize_agent_payload_maps_builder_draft():
    payload = finalize_agent_payload(
        {
            "name": "SOP 助手",
            "description": "帮助内部团队查询 SOP",
            "welcome_message": "你好，我来帮你查 SOP。",
            "system_prompt": "你是一个 SOP 助手。",
            "model_id": "deepseek-v4-flash",
            "temperature": 0.2,
            "allowed_tools": {"search_knowledge_base": True},
            "selected_kb_ids": ["kb-1"],
            "kb_must_cite": True,
            "web_search_enabled": False,
        }
    )
    assert payload["name"] == "SOP 助手"
    assert payload["tools_config"]["search_knowledge_base"] is True
    assert payload["kb_ids"] == ["kb-1"]


def test_builder_api_roundtrip_and_confirm():
    session_resp = client.post("/agents/builder/sessions", json={"template_key": "customer_service"})
    assert session_resp.status_code == 200
    session = session_resp.json()
    assert session["draft"]["template_key"] == "customer_service"

    chat_resp = client.post(
        "/agents/builder/chat",
        json={
            "builder_session_id": session["builder_session_id"],
            "message": "这个 Agent 给内部团队用，主要回答 SOP 问题",
            "selected_kb_ids": ["kb-demo-1"],
        },
    )
    assert chat_resp.status_code == 200
    updated = chat_resp.json()
    assert updated["draft"]["goal"]
    assert updated["messages"]

    confirm_resp = client.post(
        "/agents/builder/confirm",
        json={
            "builder_session_id": session["builder_session_id"],
            "draft": {
                **updated["draft"],
                "audience": "内部团队",
                "selected_kb_ids": ["kb-demo-1"],
                "kb_ids": ["kb-demo-1"],
                "ready_to_create": True,
                "missing_fields": [],
            },
        },
    )
    assert confirm_resp.status_code == 201
    created = confirm_resp.json()
    assert created["name"]
    assert created["owner_id"] == "builder-user-1"


def test_builder_preview_returns_reply():
    session_resp = client.post("/agents/builder/sessions", json={"template_key": "summary"})
    assert session_resp.status_code == 200
    session = session_resp.json()

    preview_resp = client.post(
        "/agents/builder/preview",
        json={
            "builder_session_id": session["builder_session_id"],
            "draft": {
                **session["draft"],
                "goal": "总结客户沟通并给出下一步建议",
                "audience": "销售团队",
                "ready_to_create": True,
                "missing_fields": [],
                "system_prompt": "你是一个销售总结助手。",
            },
            "message": "请总结这次客户沟通，并给出三条跟进建议。",
        },
    )
    assert preview_resp.status_code == 200
    payload = preview_resp.json()
    assert isinstance(payload["reply"], str)
    assert payload["reply"]
