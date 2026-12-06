"""Snapshot and verify submission artifacts."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .core import ProcessManager, hash_file


class FileArtifactStore:
    def collect(self, manager: ProcessManager, destination: Path, manifest: Path) -> dict[str, str]:
        try:
            manager.snapshot(destination)
        except Exception:
            shutil.rmtree(destination, ignore_errors=True)
            raise
        entries = {
            str(path.relative_to(destination)): hash_file(path)
            for path in destination.rglob("*")
            if path.is_file() and not path.is_symlink()
        }
        manifest.write_text(json.dumps(entries, indent=2, sort_keys=True))
        return entries

    def verify(self, destination: Path, manifest: Path) -> bool:
        if not destination.is_dir() or not manifest.is_file():
            return False
        if any(path.is_symlink() for path in destination.rglob("*")):
            return False
        expected: Any = json.loads(manifest.read_text())
        actual = {
            str(path.relative_to(destination)): hash_file(path)
            for path in destination.rglob("*")
            if path.is_file()
        }
        return isinstance(expected, dict) and expected == actual
