"""Command-line interface for repo-backed Codex skills."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from . import __version__
from .skill_repo import (
    SkillRepoError,
    ValidationFailure,
    export_skills,
    import_skills,
    install_skills,
    validate_skills_dir,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="agentic-skills",
        description="Manage repo-backed Codex skills.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser(
        "import",
        help="Copy non-system skills from a Codex home into the repository.",
    )
    import_parser.add_argument(
        "--source",
        type=Path,
        default=Path("~/.codex/skills"),
        help="Source Codex skills directory.",
    )
    import_parser.add_argument(
        "--dest",
        type=Path,
        default=Path("skills"),
        help="Destination repository skills directory.",
    )
    import_parser.set_defaults(handler=_run_import)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate repo-managed skill directories.",
    )
    validate_parser.add_argument(
        "--skills-dir",
        type=Path,
        default=Path("skills"),
        help="Skills directory to validate.",
    )
    validate_parser.set_defaults(handler=_run_validate)

    install_parser = subparsers.add_parser(
        "install",
        help="Install repo-managed skills into a Codex home.",
    )
    install_parser.add_argument(
        "--source",
        type=Path,
        default=Path("skills"),
        help="Source repository skills directory.",
    )
    install_parser.add_argument(
        "--target",
        type=Path,
        default=Path("~/.codex/skills"),
        help="Destination Codex skills directory.",
    )
    install_parser.set_defaults(handler=_run_install)

    export_parser = subparsers.add_parser(
        "export",
        help="Export repo-managed skills as a tar.gz archive.",
    )
    export_parser.add_argument(
        "--source",
        type=Path,
        default=Path("skills"),
        help="Source repository skills directory.",
    )
    export_parser.add_argument(
        "--output",
        type=Path,
        default=Path("dist") / f"agentic-skills-skills-{__version__}.tar.gz",
        help="Archive path to create.",
    )
    export_parser.set_defaults(handler=_run_export)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        handler = cast(Callable[[argparse.Namespace], int], args.handler)
        return handler(args)
    except ValidationFailure as error:
        for item in error.errors:
            print(item, file=sys.stderr)
        return 1
    except SkillRepoError as error:
        print(str(error), file=sys.stderr)
        return 1


def _run_import(args: argparse.Namespace) -> int:
    result = import_skills(args.source, args.dest)
    print(f"Imported {len(result.copied)} skill(s) into {result.destination}")
    for name in result.copied:
        print(name)
    return 0


def _run_validate(args: argparse.Namespace) -> int:
    metadata = validate_skills_dir(args.skills_dir)
    print(f"Validated {len(metadata)} skill(s) in {args.skills_dir.expanduser()}")
    for item in metadata:
        print(item.name)
    return 0


def _run_install(args: argparse.Namespace) -> int:
    result = install_skills(args.source, args.target)
    print(f"Installed {len(result.copied)} skill(s) into {result.destination}")
    for name in result.copied:
        print(name)
    return 0


def _run_export(args: argparse.Namespace) -> int:
    result = export_skills(args.source, args.output)
    print(f"Exported {len(result.archived)} skill(s) to {result.output_path}")
    for name in result.archived:
        print(name)
    return 0
