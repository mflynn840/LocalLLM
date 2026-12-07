"""Shared pytest fixtures and category markers."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.support import REPO_ROOT, load_repo_module


WEB_TOOLS_PATH = REPO_ROOT / "services" / "web-tools"
if str(WEB_TOOLS_PATH) not in sys.path:
    sys.path.insert(0, str(WEB_TOOLS_PATH))


@pytest.fixture(autouse=True)
def _no_secret_env(monkeypatch):
    """Keep developer credentials out of test behavior and failure output."""
    for name in (
        "LITELLM_API_KEY",
        "LITELLM_MASTER_KEY",
        "OPENHANDS_API_KEY",
        "ORCA_API_TOKEN",
        "HF_TOKEN",
        "OH_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture
def load_module():
    """Return the common loader for scripts that are not importable packages."""
    return load_repo_module


@pytest.fixture
def run_python(repo_root):
    """Run a repository Python entry point with the active test interpreter."""

    def run(relative_path: str, *args: str, **kwargs):
        return subprocess.run(
            [sys.executable, str(repo_root / relative_path), *args],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
            **kwargs,
        )

    return run


def pytest_collection_modifyitems(items):
    categories = {"unit", "integration", "smoke", "system"}
    for item in items:
        relative = Path(str(item.path)).relative_to(REPO_ROOT / "tests")
        for part in relative.parts[:-1]:
            if part in categories:
                item.add_marker(getattr(pytest.mark, part))
            if part == "sdk":
                item.add_marker(pytest.mark.sdk)
