"""
LLM Provider 元数据。

根据 settings.OPENAI_BASE_URL 自动识别当前后端连接的 LLM 厂商，
并返回该厂商常用的、可以直接填到 OPENAI_MODEL 里的模型清单。

用途：
  - 前端 Agent 创建页『模型』下拉框动态显示可用模型
  - 避免硬编码 gpt-4o-mini（在非 OpenAI provider 下会 400）
"""

from __future__ import annotations

from typing import TypedDict

from .config import settings


class ModelOption(TypedDict):
    id: str          # 用于 API 调用的模型名
    label: str       # 显示给用户看的名字（含简短说明）
    free: bool       # 是否完全免费（仅做提示）


class ProviderInfo(TypedDict):
    provider: str    # 厂商代号
    provider_label: str  # 显示给用户的厂商名
    base_url: str    # 当前生效的 base_url（脱敏）
    current: str     # 当前生效的 OPENAI_MODEL
    models: list[ModelOption]


# ─── 各厂商常用模型清单 ──────────────────────────────────────────────────────

_ZHIPU_MODELS: list[ModelOption] = [
    {"id": "glm-4-flash", "label": "GLM-4-Flash（免费 · 快速）", "free": True},
    {"id": "glm-4-air", "label": "GLM-4-Air（平衡，超低价）", "free": False},
    {"id": "glm-4-airx", "label": "GLM-4-AirX（高速）", "free": False},
    {"id": "glm-4-plus", "label": "GLM-4-Plus（旗舰）", "free": False},
    {"id": "glm-4-long", "label": "GLM-4-Long（128K 上下文）", "free": False},
]

_DEEPSEEK_MODELS: list[ModelOption] = [
    {"id": "deepseek-v4-flash", "label": "DeepSeek V4 Flash（推荐 · 快速）", "free": False},
    {"id": "deepseek-chat", "label": "DeepSeek-Chat（V3，通用）", "free": False},
    {"id": "deepseek-reasoner", "label": "DeepSeek-Reasoner（R1，推理）", "free": False},
]

_MOONSHOT_MODELS: list[ModelOption] = [
    {"id": "moonshot-v1-8k", "label": "Moonshot v1（8K 上下文）", "free": False},
    {"id": "moonshot-v1-32k", "label": "Moonshot v1（32K 上下文）", "free": False},
    {"id": "moonshot-v1-128k", "label": "Moonshot v1（128K 上下文）", "free": False},
]

_SILICONFLOW_MODELS: list[ModelOption] = [
    {"id": "Qwen/Qwen2.5-7B-Instruct", "label": "Qwen2.5-7B（免费）", "free": True},
    {"id": "Qwen/Qwen2.5-72B-Instruct", "label": "Qwen2.5-72B（高质量）", "free": False},
    {"id": "deepseek-ai/DeepSeek-V3", "label": "DeepSeek-V3（高质量）", "free": False},
    {"id": "meta-llama/Meta-Llama-3.1-8B-Instruct", "label": "Llama3.1-8B（免费）", "free": True},
]

_DASHSCOPE_MODELS: list[ModelOption] = [
    {"id": "qwen-turbo", "label": "Qwen-Turbo（极速）", "free": False},
    {"id": "qwen-plus", "label": "Qwen-Plus（平衡）", "free": False},
    {"id": "qwen-max", "label": "Qwen-Max（旗舰）", "free": False},
    {"id": "qwen-long", "label": "Qwen-Long（长文本）", "free": False},
]

_OPENAI_MODELS: list[ModelOption] = [
    {"id": "gpt-4o-mini", "label": "GPT-4o mini（推荐 · 性价比）", "free": False},
    {"id": "gpt-4o", "label": "GPT-4o（高质量）", "free": False},
    {"id": "gpt-4.1-mini", "label": "GPT-4.1 mini", "free": False},
    {"id": "gpt-4.1", "label": "GPT-4.1", "free": False},
]

_AIGOCODE_MODELS: list[ModelOption] = [
    # aigocode 是聚合中转商，能用 Claude / GPT / Gemini 系列
    {"id": "claude-haiku", "label": "Claude Haiku（轻量快速）", "free": False},
    {"id": "claude-sonnet-4-5", "label": "Claude Sonnet 4.5（推荐）", "free": False},
    {"id": "claude-opus-4-5", "label": "Claude Opus 4.5（旗舰）", "free": False},
    {"id": "gpt-4o-mini", "label": "GPT-4o mini", "free": False},
    {"id": "gpt-4o", "label": "GPT-4o", "free": False},
]


# (base_url 关键词, provider, provider_label, models) 顺序匹配
_PROVIDER_RULES: list[tuple[str, str, str, list[ModelOption]]] = [
    ("bigmodel.cn",       "zhipu",       "智谱 BigModel",      _ZHIPU_MODELS),
    ("deepseek",          "deepseek",    "DeepSeek",          _DEEPSEEK_MODELS),
    ("moonshot.cn",       "moonshot",    "Moonshot 月之暗面",  _MOONSHOT_MODELS),
    ("siliconflow",       "siliconflow", "SiliconFlow 硅基流动", _SILICONFLOW_MODELS),
    ("dashscope.aliyuncs", "dashscope",  "阿里通义 DashScope", _DASHSCOPE_MODELS),
    ("aigocode.com",      "aigocode",    "AiGoCode 中转",     _AIGOCODE_MODELS),
    ("openai.com",        "openai",      "OpenAI 官方",       _OPENAI_MODELS),
]


def get_current_provider() -> ProviderInfo:
    """根据 settings.OPENAI_BASE_URL 推断当前 provider 及其模型清单。"""
    base_url = (settings.OPENAI_BASE_URL or "").lower()
    current = settings.OPENAI_MODEL or "deepseek-v4-flash"

    matched_provider = "unknown"
    matched_label = "未识别厂商"
    matched_models: list[ModelOption] = []

    for keyword, provider_id, label, models in _PROVIDER_RULES:
        if keyword in base_url:
            matched_provider = provider_id
            matched_label = label
            matched_models = list(models)
            break

    # 兜底：未识别的 base_url 至少返回当前模型，避免下拉框空白
    if not matched_models:
        matched_models = [
            {"id": current, "label": f"{current}（当前配置）", "free": False},
        ]

    # 确保当前模型在列表里（即使不在预设清单里也能选）
    if current and not any(m["id"] == current for m in matched_models):
        matched_models.insert(
            0,
            {"id": current, "label": f"{current}（当前配置）", "free": False},
        )

    return {
        "provider": matched_provider,
        "provider_label": matched_label,
        "base_url": settings.OPENAI_BASE_URL or "",
        "current": current,
        "models": matched_models,
    }


def resolve_model(requested_model: str | None) -> str:
    """
    自动降级解析：
      - 如果 requested_model 在当前 provider 的模型清单里，直接返回它
      - 否则 fallback 到 settings.OPENAI_MODEL，避免老 Agent 用 gpt-4o-mini 调智谱报 400

    用法：在每个调用 client.chat.completions.create(model=...) 的地方包一层，
    让用户切换 LLM provider 后老 Agent 也能正常工作（无需手动同步 model_id）。
    """
    fallback = settings.OPENAI_MODEL or "deepseek-v4-flash"
    if not requested_model:
        return fallback
    info = get_current_provider()
    valid_ids = {m["id"] for m in info["models"]}
    if requested_model in valid_ids:
        return requested_model
    return fallback
