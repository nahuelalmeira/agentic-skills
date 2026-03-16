from __future__ import annotations

import tarfile
from pathlib import Path

from agentic_skills.cli import main
from tests.helpers import make_skill, make_system_skill


def test_validate_command_smoke(representative_skills_dir: Path, capsys) -> None:
    exit_code = main(["validate", "--skills-dir", str(representative_skills_dir)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Validated 2 skill(s)" in captured.out


def test_import_command_smoke(tmp_path: Path, capsys) -> None:
    source_root = tmp_path / "codex-home"
    source_root.mkdir()
    make_skill(source_root, "skill-a")
    make_skill(source_root, "skill-b")
    make_system_skill(source_root)
    destination = tmp_path / "skills"

    exit_code = main(["import", "--source", str(source_root), "--dest", str(destination)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Imported 2 skill(s)" in captured.out
    assert not (destination / ".system").exists()


def test_install_command_smoke(tmp_path: Path, capsys) -> None:
    source_root = tmp_path / "repo-skills"
    source_root.mkdir()
    make_skill(source_root, "skill-a")
    target_root = tmp_path / "codex-home"
    make_system_skill(target_root)

    exit_code = main(["install", "--source", str(source_root), "--target", str(target_root)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Installed 1 skill(s)" in captured.out
    assert (target_root / ".system" / "SKILL.md").exists()


def test_export_command_smoke(tmp_path: Path, capsys) -> None:
    source_root = tmp_path / "skills"
    source_root.mkdir()
    make_skill(source_root, "skill-a")
    output_path = tmp_path / "dist" / "skills.tar.gz"

    exit_code = main(["export", "--source", str(source_root), "--output", str(output_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Exported 1 skill(s)" in captured.out
    assert output_path.exists()
    with tarfile.open(output_path, "r:gz") as archive:
        assert "skills/skill-a/SKILL.md" in archive.getnames()
