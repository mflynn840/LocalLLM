"""Static contracts for the locally bundled OpenHands sub-agent profiles."""

from pathlib import Path

import yaml

from tests.support import REPO_ROOT


AGENTS_DIR = REPO_ROOT / "config" / "openhands-agents"
CLIENT_AGENTS_DIR = REPO_ROOT / "client" / "config" / "openhands-agents"
EXPECTED_NAMES = {
    "repo-scout",
    "test-runner",
    "diff-reviewer",
    "scoped-implementer",
}


def parse_agent(path: Path) -> tuple[dict, str]:
    parts = path.read_text(encoding="utf-8").split("---", 2)
    assert len(parts) == 3, f"{path} must have YAML frontmatter"
    return yaml.safe_load(parts[1]), parts[2].strip()


def test_local_sub_agent_definitions_are_short_and_valid():
    paths = sorted(AGENTS_DIR.glob("*.md"))
    assert {path.stem for path in paths} == EXPECTED_NAMES
    names = []
    allowed_tools = {"terminal", "file_editor", "task_tracker"}
    builtins = {"general-purpose", "code-explorer", "bash-runner", "web-researcher"}

    for path in paths:
        metadata, body = parse_agent(path)
        names.append(metadata["name"])
        assert metadata["description"].strip()
        assert metadata["tools"]
        assert set(metadata["tools"]) <= allowed_tools
        assert metadata["model"] == "inherit"
        assert metadata["name"] not in builtins
        assert len(body.split()) <= 300

    assert len(names) == len(set(names))


def test_client_agent_definitions_match_the_portable_source_copy():
    for name in EXPECTED_NAMES:
        assert (CLIENT_AGENTS_DIR / f"{name}.md").read_bytes() == (
            AGENTS_DIR / f"{name}.md"
        ).read_bytes()


def test_compose_mounts_agent_definitions_read_only():
    compose = (REPO_ROOT / "compose.yaml").read_text(encoding="utf-8")
    client_compose = (REPO_ROOT / "client" / "compose.yaml").read_text(encoding="utf-8")
    assert "./config/openhands-agents:/home/openhands/.agents/agents:ro" in compose
    assert "./config/openhands-agents:/home/openhands/.agents/agents:ro" in client_compose
