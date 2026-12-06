"""Workspace-bounded reads for Blender scripts passed by path."""

from __future__ import annotations

import os
from pathlib import Path


MAX_WORKSPACE_SCRIPT_BYTES = 1_000_000


def read_workspace_script(
    script_path: str,
    *,
    workspace_root: str | Path | None = None,
) -> tuple[Path, str]:
    """Read an existing UTF-8 Python script without leaving the workspace."""
    if not isinstance(script_path, str) or not script_path.strip():
        raise ValueError("script_path must name an existing .py file in the workspace.")

    root = Path(workspace_root or os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects"))
    root = root.expanduser().resolve(strict=True)
    requested = Path(script_path).expanduser()
    if not requested.is_absolute():
        requested = root / requested
    path = requested.resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("script_path must resolve inside the OpenHands project workspace.")
    if not path.is_file() or path.suffix.lower() != ".py":
        raise ValueError("script_path must name an existing .py file in the workspace.")
    if path.stat().st_size > MAX_WORKSPACE_SCRIPT_BYTES:
        raise ValueError(
            f"Blender script exceeds the {MAX_WORKSPACE_SCRIPT_BYTES}-byte workspace script limit."
        )
    try:
        source = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Blender scripts must be UTF-8 text.") from exc
    return path, source
