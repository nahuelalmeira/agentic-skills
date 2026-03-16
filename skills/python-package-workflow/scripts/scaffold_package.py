#!/usr/bin/env python
"""Scaffold a pure-Python package with Hatchling and a standard quality toolchain."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


PRE_COMMIT_TEMPLATE = """repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.8.4
    hooks:
      - id: ruff-format
      - id: ruff
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.12.0
    hooks:
      - id: mypy
  - repo: https://github.com/pytest-dev/pytest
    rev: 8.3.4
    hooks:
      - id: pytest
        additional_dependencies: []
"""


REQUIREMENTS_DEV_TEMPLATE = """ruff>=0.8
pytest>=8.3
mypy>=1.12
pre-commit>=3.8
build>=1.2
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create/update a pure-Python src-layout package using "
            "Hatchling, Ruff, Pytest, Mypy, Pre-commit, and CI templates."
        )
    )
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument("--dist-name", required=True, help="Distribution name (PyPI/project name).")
    parser.add_argument("--package-name", required=True, help="Import package name (Python module).")
    parser.add_argument("--description", default="TODO: add package description")
    parser.add_argument("--python-min", default="3.11", help="Minimum Python version, e.g. 3.11")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files instead of skipping them.",
    )
    return parser.parse_args()


def validate_inputs(dist_name: str, package_name: str, python_min: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", dist_name):
        raise ValueError(f"Invalid dist name: {dist_name!r}")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", package_name):
        raise ValueError(f"Invalid package name: {package_name!r}")
    if not re.fullmatch(r"\d+\.\d+", python_min):
        raise ValueError(f"Invalid --python-min value: {python_min!r}")


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def render_tokens(text: str, tokens: dict[str, str]) -> str:
    rendered = text
    for key, value in tokens.items():
        rendered = rendered.replace(key, value)
    return rendered


def write_file(
    path: Path,
    content: str,
    *,
    force: bool,
    created: list[str],
    updated: list[str],
    skipped: list[str],
) -> None:
    if path.exists() and not force:
        skipped.append(str(path))
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    path.write_text(content, encoding="utf-8")
    if existed:
        updated.append(str(path))
    else:
        created.append(str(path))


def readme_template(dist_name: str, package_name: str) -> str:
    return f"""# {dist_name}

Pure-Python package scaffolded with Hatchling and src layout.

## Development

Preferred with uv:

```bash
uv sync --all-groups
uv run ruff format .
uv run ruff check .
uv run mypy src
uv run pytest
```

Fallback with pip:

```bash
python -m pip install -e .
python -m pip install -r requirements-dev.txt
```

## Package

- Distribution name: `{dist_name}`
- Import package: `{package_name}`
"""


def init_template(package_name: str) -> str:
    return f"""\"\"\"{package_name} package.\"\"\"

__all__ = ["__version__"]
__version__ = "0.1.0"
"""


def test_template(package_name: str) -> str:
    return f"""import importlib


def test_package_import() -> None:
    module = importlib.import_module("{package_name}")
    assert hasattr(module, "__version__")
"""


def main() -> None:
    args = parse_args()

    project_root = args.project_root.resolve()
    validate_inputs(args.dist_name, args.package_name, args.python_min)

    python_target = f"py{args.python_min.replace('.', '')}"

    skill_root = Path(__file__).resolve().parents[1]
    references_dir = skill_root / "references"

    tokens = {
        "__DIST_NAME__": args.dist_name,
        "__PACKAGE_NAME__": args.package_name,
        "__DESCRIPTION__": args.description,
        "__PYTHON_MIN__": args.python_min,
        "__PYTHON_TARGET__": python_target,
    }

    pyproject = render_tokens(load_text(references_dir / "pyproject-template.toml"), tokens)
    github_ci = render_tokens(load_text(references_dir / "ci-github.yml"), tokens)
    gitlab_ci = render_tokens(load_text(references_dir / "ci-gitlab.yml"), tokens)

    file_map: dict[Path, str] = {
        project_root / "pyproject.toml": pyproject,
        project_root / "README.md": readme_template(args.dist_name, args.package_name),
        project_root / "requirements-dev.txt": REQUIREMENTS_DEV_TEMPLATE,
        project_root / ".pre-commit-config.yaml": PRE_COMMIT_TEMPLATE,
        project_root / ".github" / "workflows" / "ci.yml": github_ci,
        project_root / ".gitlab-ci.yml": gitlab_ci,
        project_root / "src" / args.package_name / "__init__.py": init_template(args.package_name),
        project_root / "tests" / "test_import.py": test_template(args.package_name),
    }

    created: list[str] = []
    updated: list[str] = []
    skipped: list[str] = []

    for path, content in file_map.items():
        write_file(
            path,
            content,
            force=args.force,
            created=created,
            updated=updated,
            skipped=skipped,
        )

    print("Scaffold complete")
    print(f"Project root: {project_root}")
    print(f"Created: {len(created)}")
    print(f"Updated: {len(updated)}")
    print(f"Skipped: {len(skipped)}")

    if created:
        print("Created files:")
        for item in created:
            print(f"  - {item}")
    if updated:
        print("Updated files:")
        for item in updated:
            print(f"  - {item}")
    if skipped:
        print("Skipped files (use --force to overwrite):")
        for item in skipped:
            print(f"  - {item}")


if __name__ == "__main__":
    main()
