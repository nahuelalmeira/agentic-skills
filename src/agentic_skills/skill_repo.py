"""Skill repository operations for validation, sync, and export."""

from __future__ import annotations

import re
import shutil
import tarfile
from dataclasses import dataclass
from pathlib import Path

SKILL_FILE_NAME = "SKILL.md"
_FRONTMATTER_DELIMITER = "---"
_FRONTMATTER_LINE_RE = re.compile(r"^(?P<key>[A-Za-z0-9_-]+)\s*:\s*(?P<value>.*)$")


class SkillRepoError(Exception):
    """Base error raised for repository operations."""


class ValidationFailure(SkillRepoError):
    """Raised when one or more skills fail validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class SkillMetadata:
    """Validated metadata extracted from a skill."""

    directory: Path
    name: str
    description: str


@dataclass(frozen=True)
class SyncResult:
    """Result for import/install operations."""

    destination: Path
    copied: tuple[str, ...]


@dataclass(frozen=True)
class ExportResult:
    """Result for export operations."""

    output_path: Path
    archived: tuple[str, ...]


def validate_skills_dir(skills_dir: Path) -> list[SkillMetadata]:
    """Validate every managed skill directory inside `skills_dir`."""
    root = _require_directory(skills_dir, label="Skills directory")
    metadata: list[SkillMetadata] = []
    errors: list[str] = []

    for skill_dir in _discover_skill_dirs(root):
        try:
            metadata.append(_validate_skill_dir(skill_dir))
        except SkillRepoError as error:
            errors.append(str(error))

    if errors:
        raise ValidationFailure(errors)

    return metadata


def import_skills(source_root: Path, dest_root: Path) -> SyncResult:
    """Copy non-system skills from a Codex home into a repo skills directory."""
    return _sync_skills(source_root, dest_root, source_label="Source skills directory")


def install_skills(source_root: Path, target_root: Path) -> SyncResult:
    """Install repo-managed skills into a target Codex home."""
    return _sync_skills(source_root, target_root, source_label="Source skills directory")


def export_skills(source_root: Path, output_path: Path) -> ExportResult:
    """Export repo-managed skills as a tar.gz archive."""
    root = _require_directory(source_root, label="Source skills directory")
    managed_dirs = _discover_skill_dirs(root)
    archive_path = output_path.expanduser()
    archive_path.parent.mkdir(parents=True, exist_ok=True)

    with tarfile.open(archive_path, mode="w:gz") as archive:
        for skill_dir in managed_dirs:
            archive.add(skill_dir, arcname=str(Path(root.name) / skill_dir.name))

    return ExportResult(
        output_path=archive_path,
        archived=tuple(skill_dir.name for skill_dir in managed_dirs),
    )


def _sync_skills(source_root: Path, dest_root: Path, *, source_label: str) -> SyncResult:
    source = _require_directory(source_root, label=source_label)
    destination = dest_root.expanduser()
    destination.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    for skill_dir in _discover_skill_dirs(source):
        target_dir = destination / skill_dir.name
        _replace_path(target_dir)
        shutil.copytree(skill_dir, target_dir)
        copied.append(skill_dir.name)

    return SyncResult(destination=destination, copied=tuple(copied))


def _validate_skill_dir(skill_dir: Path) -> SkillMetadata:
    skill_file = skill_dir / SKILL_FILE_NAME
    if not skill_file.is_file():
        raise SkillRepoError(f"Missing {SKILL_FILE_NAME}: {skill_file}")

    frontmatter = _parse_frontmatter(skill_file)
    name = frontmatter.get("name", "").strip()
    description = frontmatter.get("description", "").strip()

    if not name:
        raise SkillRepoError(f"Missing frontmatter field 'name' in {skill_file}")
    if not description:
        raise SkillRepoError(f"Missing frontmatter field 'description' in {skill_file}")
    if skill_dir.name != name:
        raise SkillRepoError(
            f"Skill directory name '{skill_dir.name}' does not match frontmatter name "
            f"'{name}' in {skill_file}"
        )

    return SkillMetadata(directory=skill_dir, name=name, description=description)


def _parse_frontmatter(skill_file: Path) -> dict[str, str]:
    try:
        text = skill_file.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise SkillRepoError(f"Unable to decode {skill_file} as UTF-8") from error
    except OSError as error:
        raise SkillRepoError(f"Unable to read {skill_file}: {error}") from error

    lines = text.splitlines()
    if not lines or lines[0].strip() != _FRONTMATTER_DELIMITER:
        raise SkillRepoError(f"Missing YAML frontmatter opening delimiter in {skill_file}")

    closing_index = _find_frontmatter_closing_line(lines, skill_file)
    frontmatter_lines = lines[1:closing_index]
    if not frontmatter_lines:
        raise SkillRepoError(f"Empty YAML frontmatter in {skill_file}")

    metadata: dict[str, str] = {}
    for line_number, line in enumerate(frontmatter_lines, start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        match = _FRONTMATTER_LINE_RE.match(line)
        if match is None:
            raise SkillRepoError(f"Malformed frontmatter line {line_number} in {skill_file}")

        key = match.group("key")
        raw_value = match.group("value").strip()
        if raw_value[:1] in {"|", ">", "[", "{"}:
            raise SkillRepoError(
                f"Unsupported frontmatter value for '{key}' on line {line_number} in {skill_file}"
            )
        if key in metadata:
            raise SkillRepoError(f"Duplicate frontmatter key '{key}' in {skill_file}")

        metadata[key] = _strip_quotes(raw_value)

    return metadata


def _find_frontmatter_closing_line(lines: list[str], skill_file: Path) -> int:
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == _FRONTMATTER_DELIMITER:
            return index
    raise SkillRepoError(f"Missing YAML frontmatter closing delimiter in {skill_file}")


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _require_directory(path: Path, *, label: str) -> Path:
    directory = path.expanduser()
    if not directory.exists():
        raise SkillRepoError(f"{label} does not exist: {directory}")
    if not directory.is_dir():
        raise SkillRepoError(f"{label} is not a directory: {directory}")
    return directory


def _discover_skill_dirs(root: Path) -> list[Path]:
    return sorted(
        path for path in root.iterdir() if path.is_dir() and not path.name.startswith(".")
    )


def _replace_path(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
        return
    path.unlink()
