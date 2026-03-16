from __future__ import annotations

import tarfile
from pathlib import Path

import pytest

from agentic_skills.skill_repo import (
    ValidationFailure,
    export_skills,
    import_skills,
    install_skills,
    validate_skills_dir,
)
from tests.helpers import make_skill, make_system_skill, write_text


def test_validate_skills_dir_accepts_representative_structure(
    representative_skills_dir: Path,
) -> None:
    metadata = validate_skills_dir(representative_skills_dir)

    assert [item.name for item in metadata] == [
        "n8n-code-javascript",
        "python-package-workflow",
    ]


@pytest.mark.parametrize(
    ("skill_name", "setup"),
    [
        ("missing-skill-file", lambda root: (root / "missing-skill-file").mkdir()),
        (
            "malformed-frontmatter",
            lambda root: write_text(
                root / "malformed-frontmatter" / "SKILL.md",
                "---\nname malformed\n---\n",
            ),
        ),
        (
            "missing-name",
            lambda root: write_text(
                root / "missing-name" / "SKILL.md",
                "---\ndescription: missing name\n---\n",
            ),
        ),
        (
            "missing-description",
            lambda root: write_text(
                root / "missing-description" / "SKILL.md",
                "---\nname: missing-description\n---\n",
            ),
        ),
        (
            "folder-name-mismatch",
            lambda root: write_text(
                root / "folder-name-mismatch" / "SKILL.md",
                "---\nname: different-name\ndescription: mismatch\n---\n",
            ),
        ),
    ],
)
def test_validate_skills_dir_reports_expected_failures(
    tmp_path: Path,
    skill_name: str,
    setup,
) -> None:
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    setup(skills_dir)

    with pytest.raises(ValidationFailure) as error:
        validate_skills_dir(skills_dir)

    assert skill_name in str(error.value)


def test_import_skills_skips_system_directory(tmp_path: Path) -> None:
    source_root = tmp_path / "codex-home"
    source_root.mkdir()
    make_skill(source_root, "skill-a")
    make_skill(source_root, "skill-b", extra_files={"docs/guide.md": "guide\n"})
    make_system_skill(source_root)

    destination = tmp_path / "repo-skills"
    result = import_skills(source_root, destination)

    assert result.copied == ("skill-a", "skill-b")
    assert (destination / "skill-b" / "docs" / "guide.md").exists()
    assert not (destination / ".system").exists()


def test_install_skills_preserves_unmanaged_target_content(tmp_path: Path) -> None:
    source_root = tmp_path / "repo-skills"
    source_root.mkdir()
    make_skill(source_root, "skill-a", extra_files={"README.md": "new\n"})

    target_root = tmp_path / "codex-home"
    make_skill(target_root, "skill-a", extra_files={"README.md": "old\n"})
    make_system_skill(target_root)
    write_text(target_root / "unrelated-skill" / "note.txt", "preserve me\n")

    result = install_skills(source_root, target_root)

    assert result.copied == ("skill-a",)
    assert (target_root / "skill-a" / "README.md").read_text(encoding="utf-8") == "new\n"
    assert (target_root / ".system" / "SKILL.md").exists()
    assert (target_root / "unrelated-skill" / "note.txt").exists()


def test_export_skills_creates_archive_with_only_managed_skills(tmp_path: Path) -> None:
    source_root = tmp_path / "skills"
    source_root.mkdir()
    make_skill(source_root, "skill-a")
    make_skill(source_root, "skill-b", extra_files={"README.md": "docs\n"})
    make_system_skill(source_root)
    output_path = tmp_path / "dist" / "skills.tar.gz"

    result = export_skills(source_root, output_path)

    assert result.archived == ("skill-a", "skill-b")
    with tarfile.open(output_path, "r:gz") as archive:
        names = archive.getnames()
    assert "skills/skill-a/SKILL.md" in names
    assert "skills/skill-b/README.md" in names
    assert not any(name.startswith("skills/.system") for name in names)
