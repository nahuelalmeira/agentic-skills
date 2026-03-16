# Release Checklist (Manual SemVer)

1. Confirm changelog/notes for the release.
2. Bump `project.version` in `pyproject.toml` using SemVer.
3. Run local checks:
   - `uv run ruff format --check .`
   - `uv run ruff check .`
   - `uv run mypy src`
   - `uv run pytest`
4. Build distributions:
   - `python -m build`
5. Verify artifacts in `dist/` (`.whl` and `.tar.gz`).
6. Commit and tag (`vX.Y.Z`).
7. Publish with your preferred workflow (for example, trusted publishing or Twine).
