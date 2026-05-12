"""Skill 加载器：把 backend/skills/<name>/SKILL.md 的正文按需注入 system prompt。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

# skills 目录与本文件同属 backend/ 下，使用相对路径定位，与运行目录无关
_SKILLS_ROOT = Path(__file__).parent.parent / "skills"


def _strip_frontmatter(text: str) -> str:
    """去掉 SKILL.md 顶部的 YAML frontmatter，返回正文。

    frontmatter 形如：
        ---
        name: xxx
        description: yyy
        ---
        <body>
    """
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return stripped
    parts = stripped.split("---", 2)
    if len(parts) < 3:
        return stripped
    return parts[2].lstrip("\n")


class SkillLoader:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def list_skills(self) -> list[str]:
        if not self.root.exists():
            return []
        return [p.parent.name for p in self.root.rglob("SKILL.md")]

    @lru_cache(maxsize=64)
    def load_skill_body(self, name: str) -> str | None:
        """返回 SKILL.md 的正文（去掉 frontmatter），找不到返回 None。

        lru_cache 让 prompt 注入路径零 I/O，仅首次读取。
        """
        path = self.root / name / "SKILL.md"
        if not path.exists():
            return None
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            return None
        return _strip_frontmatter(raw).strip() or None


skill_loader = SkillLoader(_SKILLS_ROOT)


def select_skills_for(agent_cfg: dict) -> list[str]:
    """根据 Agent 配置决定要注入哪些 skill。

    规则（按工具签名自动推断，无需 Agent 显式声明 skill_keys）：
    - builder agent 独享 agent_builder
    - 其他 Agent 默认带 reply_suggestion + safety_check（IM 场景通用最佳实践）
    - 勾了 escalate_to_human → 追加 customer_service
    - 勾了 translate_text → 追加 translation
    """
    if agent_cfg.get("is_builder_agent"):
        return ["agent_builder"]
    tools_config = agent_cfg.get("tools_config") or {}
    skills: list[str] = ["reply_suggestion", "safety_check"]
    # 同时识别新旧 key（兼容历史数据）
    if tools_config.get("escalate_to_human"):
        skills.append("customer_service")
    if tools_config.get("translate_text") or tools_config.get("translate"):
        skills.append("translation")
    return skills


SKILL_LABELS: dict[str, str] = {
    "reply_suggestion": "回复建议",
    "safety_check": "安全与合规",
    "customer_service": "客服处理",
    "translation": "翻译",
    "agent_builder": "Agent 构建",
}


def render_skill_section(agent_cfg: dict) -> str:
    """返回拼进 system prompt 的「行为准则」段落；如无 skill 命中则返回空串。"""
    skill_keys = select_skills_for(agent_cfg)
    blocks: list[str] = []
    for key in skill_keys:
        body = skill_loader.load_skill_body(key)
        if not body:
            continue
        label = SKILL_LABELS.get(key, key)
        blocks.append(f"# {label}\n{body}")
    if not blocks:
        return ""
    return "【行为准则（按此场景默认 Skill）】\n" + "\n\n".join(blocks)
