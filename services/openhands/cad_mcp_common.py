"""Shared, workspace-scoped helpers for the local CAD MCP tools."""

from __future__ import annotations

import os
from pathlib import Path


WORKSPACE_ROOT = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
ALLOWED_ROOTS = tuple(dict.fromkeys((Path("/projects").resolve(), WORKSPACE_ROOT)))
SENSITIVE_NAMES = {".env", ".npmrc", "id_rsa", "id_ed25519", "credentials.json"}
SENSITIVE_SUFFIXES = {".pem", ".key"}


def workspace_path(raw_path: str, *, must_exist: bool = False) -> Path:
    """Resolve a path under the shared workspace and reject credentials/escapes."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("A non-empty workspace path is required.")
    path = Path(raw_path)
    if not path.is_absolute():
        path = WORKSPACE_ROOT / path
    resolved = path.resolve(strict=must_exist)
    if not any(resolved == root or root in resolved.parents for root in ALLOWED_ROOTS):
        raise ValueError("Path must be inside the configured project workspace.")
    if resolved.name in SENSITIVE_NAMES or resolved.suffix.lower() in SENSITIVE_SUFFIXES:
        raise ValueError("Credential and private-key files are not available to CAD tools.")
    return resolved


def workspace_output_path(raw_path: str, *, suffix: str | None = None) -> Path:
    """Resolve a new workspace output path and safely create its parent."""
    target = workspace_path(raw_path)
    if suffix and target.suffix.lower() != suffix.lower():
        raise ValueError(f"Output path must end with {suffix}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Resolve once more after mkdir to catch a concurrently introduced symlink.
    return workspace_path(str(target))


def bounded_text(value: str, limit: int = 48_000) -> str:
    """Keep command output compact enough for a model context."""
    if len(value) <= limit:
        return value
    return value[:limit] + f"\n...[truncated; {len(value) - limit} characters omitted]"
