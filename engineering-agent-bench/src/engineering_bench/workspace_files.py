"""File access rooted at a workspace directory, without following symlinks."""

from __future__ import annotations

import os
from pathlib import Path


def _parts(name: str) -> tuple[str, ...]:
    path = Path(name)
    if path.is_absolute() or not path.parts or any(part in (".", "..") for part in path.parts):
        raise ValueError("invalid workspace path")
    return path.parts


def _parent(root: Path, name: str, create: bool) -> tuple[int, str]:
    parts = _parts(name)
    current = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            if create:
                try:
                    os.mkdir(part, dir_fd=current)
                except FileExistsError:
                    pass
            following = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
            os.close(current)
            current = following
        return current, parts[-1]
    except BaseException:
        os.close(current)
        raise


def read_file(root: Path, name: str, limit: int = 16000) -> str:
    parent, leaf = _parent(root, name, False)
    try:
        fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            import stat

            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("file is not a regular file")
            content = os.read(fd, limit)
            try:
                return content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(
                    "file is binary or is not UTF-8 text; read_file only supports text"
                ) from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def write_file(root: Path, name: str, content: str) -> None:
    parent, leaf = _parent(root, name, True)
    try:
        fd = os.open(
            leaf, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644, dir_fd=parent
        )
        try:
            import stat

            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("file is not a regular file")
            os.ftruncate(fd, 0)
            with os.fdopen(fd, "w", encoding="utf-8", closefd=False) as stream:
                stream.write(content)
        finally:
            os.close(fd)
    finally:
        os.close(parent)
