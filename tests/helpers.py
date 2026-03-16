from __future__ import annotations

from pathlib import Path

SYSTEM_SKILL_CONTENT = "---\nname: .system\ndescription: hidden\n---\n"


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def make_skill(
    root: Path,
    name: str,
    *,
    description: str = "Skill description",
    extra_files: dict[str, str] | None = None,
) -> Path:
    skill_dir = root / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    write_text(
        skill_dir / "SKILL.md",
        (f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n"),
    )
    for relative_path, content in (extra_files or {}).items():
        write_text(skill_dir / relative_path, content)
    return skill_dir


def make_system_skill(root: Path) -> Path:
    system_dir = root / ".system"
    write_text(system_dir / "SKILL.md", SYSTEM_SKILL_CONTENT)
    return system_dir
