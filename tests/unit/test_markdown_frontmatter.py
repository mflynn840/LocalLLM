"""Keep editor-generated metadata out of repository Markdown frontmatter."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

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
        if path == REPO_ROOT / "production-readiness-review.md":
            # This is the user-supplied review input and remains byte-for-byte
            # untouched while its findings are being applied.
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        first = next((index for index, line in enumerate(lines) if line.strip()), None)
        if first is None:
            continue
        if lines[first] == "---":
            end = next((index for index in range(first + 1, min(len(lines), first + 32))
                        if lines[index] == "---"), None)
            if end is None:
                continue
            if any(re.match(r"^\s*(?:noteId|tags)\s*:", line)
                   for line in lines[first + 1:end]):
                offenders.append(str(path.relative_to(REPO_ROOT)))
        elif lines[first].startswith("noteId:"):
            offenders.append(str(path.relative_to(REPO_ROOT)))

    assert offenders == [], "Remove editor-injected noteId/tags metadata: " + ", ".join(offenders)


def test_frontmatter_injector_is_marked_unwanted_for_this_workspace():
    extensions = json.loads(
        (REPO_ROOT / ".vscode" / "extensions.json").read_text(encoding="utf-8")
    )
    assert "eighthundreds.notebook" in extensions.get("unwantedRecommendations", [])
