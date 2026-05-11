from pathlib import Path

# skills 目录与本文件同属 backend/ 下，使用相对路径定位，与运行目录无关
_SKILLS_ROOT = Path(__file__).parent.parent / "skills"


class SkillLoader:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def list_skills(self) -> list[str]:
        return [p.parent.name for p in self.root.rglob("SKILL.md")]


skill_loader = SkillLoader(_SKILLS_ROOT)
