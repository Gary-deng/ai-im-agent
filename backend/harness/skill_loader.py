from pathlib import Path


class SkillLoader:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def list_skills(self) -> list[str]:
        return [p.parent.name for p in self.root.rglob("SKILL.md")]


skill_loader = SkillLoader("D:/AI/ai-im-agent/backend/skills")
