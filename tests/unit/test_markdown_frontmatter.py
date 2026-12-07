"""Keep editor-generated metadata out of repository Markdown frontmatter."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from tests.support import REPO_ROOT


def tracked_markdown() -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "*.md"], cwd=REPO_ROOT,
    )
    return [REPO_ROOT / name for name in output.decode().split("\0")
            if name and (REPO_ROOT / name).is_file()]


def test_tracked_markdown_has_no_editor_note_metadata():
    offenders = []
    for path in tracked_markdown():
        lines = path.read_text(encoding="utf-8").splitlines()
        first = next((index for index, line in enumerate(lines) if line.strip()), None)
        if first is None:
            continue
        if lines[first] == "---":
            end = next((index for index in range(first + 1, len(lines))
                        if lines[index] == "---"), None)
            if end is None:
                continue
            metadata = yaml.safe_load("\n".join(lines[first + 1:end])) or {}
            if isinstance(metadata, dict) and ({"noteId", "tags"} & metadata.keys()):
                offenders.append(str(path.relative_to(REPO_ROOT)))
        elif lines[first].startswith("noteId:"):
            offenders.append(str(path.relative_to(REPO_ROOT)))

    assert offenders == [], "Remove editor-injected noteId/tags metadata: " + ", ".join(offenders)
