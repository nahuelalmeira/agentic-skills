from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import make_skill


@pytest.fixture
def representative_skills_dir(tmp_path: Path) -> Path:
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()

    make_skill(
        skills_dir,
        "n8n-code-javascript",
        description="Write JavaScript code in n8n Code nodes.",
        extra_files={
            "README.md": "# README\n",
            "COMMON_PATTERNS.md": "Use $input.all().\n",
            "DATA_ACCESS.md": "Data access notes.\n",
        },
    )
    make_skill(
        skills_dir,
        "python-package-workflow",
        description="Create or maintain pure-Python packages.",
        extra_files={
            "README.md": "# Python Package Workflow\n",
            "references/pyproject-template.toml": "[project]\nname = 'demo'\n",
            "scripts/scaffold_package.py": "#!/usr/bin/env python\n",
            "agents/openai.yaml": "display_name: Python Package Workflow\n",
        },
    )

    return skills_dir
