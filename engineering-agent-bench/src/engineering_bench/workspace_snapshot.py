"""Filtered, symlink-safe copies of agent workspaces for evaluation."""

from __future__ import annotations

import fnmatch
import shutil
import stat
from pathlib import Path


def is_excluded(relative_path: str, patterns: list[str]) -> bool:
    """Match a workspace-relative path against configured snapshot globs."""
    for pattern in patterns:
        if fnmatch.fnmatchcase(relative_path, pattern):
            return True
        if pattern.endswith("/**"):
            directory = pattern[:-3].rstrip("/")
            if (
                relative_path == directory
                or fnmatch.fnmatchcase(relative_path, directory)
                or relative_path.startswith(directory + "/")
            ):
                return True
    return False


def copy_filtered_workspace(source: Path, destination: Path, patterns: list[str]) -> None:
    """Copy only regular files not excluded by the task's snapshot policy.

    Symlinks and special files are rejected unless an excluded directory keeps
    them out of the snapshot. This lets virtual environments and downloaded
    data remain in the disposable run volume without weakening path safety.
    """
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if destination == source or destination in source.parents:
        raise ValueError("snapshot destination cannot replace or contain the source workspace")
    try:
        staged_relative = destination.relative_to(source).as_posix()
    except ValueError:
        staged_relative = None
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)

    def copy_directory(src: Path, dst: Path, relative: Path) -> None:
        for entry in sorted(src.iterdir(), key=lambda item: item.name):
            rel = (relative / entry.name).as_posix()
            if staged_relative and (
                rel == staged_relative or rel.startswith(staged_relative + "/")
            ):
                continue
            if is_excluded(rel, patterns):
                continue
            mode = entry.lstat().st_mode
            target = dst / entry.name
            if stat.S_ISLNK(mode):
                raise ValueError(f"refusing symbolic link in submission snapshot: {rel}")
            if stat.S_ISDIR(mode):
                target.mkdir()
                copy_directory(entry, target, relative / entry.name)
            elif stat.S_ISREG(mode):
                shutil.copy2(entry, target)
            else:
                raise ValueError(f"refusing special file in submission snapshot: {rel}")

    try:
        copy_directory(source, destination, Path())
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
