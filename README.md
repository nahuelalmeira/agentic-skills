# agentic-skills

This repository is the canonical source of truth for the non-system Codex skills on this machine.
The repo tracks skill directories under `skills/`, validates their required metadata, installs them
into `~/.codex/skills`, and exports them for migration to a new environment.

## Layout

- `skills/`: repo-managed skill folders copied from the local Codex home, excluding `.system`
- `src/agentic_skills/`: stdlib-based CLI for import, validate, install, and export
- `tests/`: CLI and repository behavior tests

## Development

Preferred with `uv`:

```bash
uv sync --all-groups
uv run ruff format .
uv run ruff check .
uv run mypy src
uv run pytest
```

Fallback with `pip`:

```bash
python -m pip install -e .
python -m pip install -r requirements-dev.txt
python -m ruff format .
python -m ruff check .
python -m mypy src
python -m pytest
```

## Commands

All commands are available through the installed console script:

```bash
agentic-skills --help
```

You can also run the module form during development:

```bash
python -m agentic_skills --help
```

### `agentic-skills validate`

Checks that each managed skill directory under `skills/` is structurally valid.

What it verifies:

- each immediate non-hidden subdirectory contains a `SKILL.md`
- `SKILL.md` starts with YAML frontmatter delimited by `---`
- frontmatter includes non-empty `name` and `description` fields
- the directory name matches the frontmatter `name`

What it does not verify:

- content quality of the skill instructions
- optional files such as `README.md`, `agents/openai.yaml`, `scripts/`, or `references/`
- style or linting of code bundled inside a skill

Default behavior:

- validates `skills/`
- prints the validated skill names on success
- prints all validation errors and exits non-zero on failure

Examples:

```bash
agentic-skills validate
agentic-skills validate --skills-dir skills
```

### `agentic-skills install`

Copies the repo-managed skills from `skills/` into the local Codex home so the current machine uses
the repository snapshot.

Default behavior:

- source: `skills/`
- target: `~/.codex/skills`
- overwrites target directories only when their names match a managed repo skill
- preserves `.system` and any unrelated directories already present in the target

Use this after editing or reviewing skills in the repo and wanting those changes available to Codex
locally.

Examples:

```bash
agentic-skills install
agentic-skills install --source skills --target ~/.codex/skills
```

### `agentic-skills import`

Bootstraps or refreshes the repository-managed `skills/` directory by copying non-system skills from
an existing Codex home into the repo.

Default behavior:

- source: `~/.codex/skills`
- destination: `skills/`
- copies immediate non-hidden skill directories recursively
- skips `.system` entirely
- replaces any same-name skill directory in the destination before copying the source version

Use this mainly for the initial import or for intentionally re-syncing repo content from an external
Codex home.

Examples:

```bash
agentic-skills import
agentic-skills import --source ~/.codex/skills --dest skills
```

### `agentic-skills export`

Packages the repo-managed skills into a `.tar.gz` archive for migration or backup.

Default behavior:

- source: `skills/`
- output: `dist/agentic-skills-skills-<version>.tar.gz`
- includes only the repo-managed `skills/` tree
- excludes hidden directories such as `.system`

Use this when moving your skills to another machine or storing a versioned artifact outside git.

Examples:

```bash
agentic-skills export
agentic-skills export --source skills --output dist/agentic-skills-skills-0.1.0.tar.gz
```

## Workflow

Typical repo workflow:

1. Edit skill files under `skills/`.
2. Run `agentic-skills validate`.
3. Run `agentic-skills install` to update `~/.codex/skills` on this machine.
4. Run `agentic-skills export` when you want a portable archive.

Build the Python package:

```bash
python -m build
```

## Notes

- `.system` skills remain external and are never copied into this repo.
- `install` only overwrites managed skill directories with matching names and preserves unrelated
  content already present in `~/.codex/skills`.
- `export` creates a tar.gz archive containing only the repo-managed `skills/` tree.
