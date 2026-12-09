"""Shared, workspace-scoped helpers for the local CAD MCP tools."""

from __future__ import annotations

import os
import secrets
import stat
from pathlib import Path


WORKSPACE_ROOT = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
ALLOWED_ROOTS = tuple(dict.fromkeys((Path("/projects").resolve(), WORKSPACE_ROOT)))
SENSITIVE_NAMES = {".env", ".npmrc", "id_rsa", "id_ed25519", "credentials.json"}
SENSITIVE_SUFFIXES = {".pem", ".key"}
_DIRECTORY_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_DIRECTORY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
)
_FILE_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_NONBLOCK", 0)
)


def _root_relative(path: Path) -> tuple[Path, Path]:
    """Return a lexical path relative to an allowed root without following links."""
    normalized = Path(os.path.abspath(os.fspath(path)))
    for root in ALLOWED_ROOTS:
        root = Path(os.path.abspath(os.fspath(root)))
        try:
            return root, normalized.relative_to(root)
        except ValueError:
            continue
    raise ValueError("Path must be inside the configured project workspace.")


def _open_directory(path: Path, *, create_missing: bool = False) -> int:
    """Open a directory below an allowed root by walking each component safely."""
    root, relative = _root_relative(path)
    fd = os.open(root, _DIRECTORY_FLAGS)
    try:
        for part in relative.parts:
            if part in {"", ".", ".."}:
                raise ValueError("Invalid workspace path component.")
            try:
                next_fd = os.open(part, _DIRECTORY_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create_missing:
                    raise
                try:
                    os.mkdir(part, 0o2775, dir_fd=fd)
                except FileExistsError:
                    # A concurrent creator may have installed a symlink; the
                    # O_NOFOLLOW open below rejects it.
                    pass
                next_fd = os.open(part, _DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except Exception:
        os.close(fd)
        raise


def workspace_path(raw_path: str, *, must_exist: bool = False) -> Path:
    """Validate a workspace path without following any symlink component."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("A non-empty workspace path is required.")
    path = Path(raw_path)
    if not path.is_absolute():
        path = WORKSPACE_ROOT / path
    normalized = Path(os.path.abspath(os.fspath(path)))
    root, relative = _root_relative(normalized)
    if relative == Path("."):
        fd = _open_directory(root)
        os.close(fd)
        return root
    if normalized.name in SENSITIVE_NAMES or normalized.suffix.lower() in SENSITIVE_SUFFIXES:
        raise ValueError("Credential and private-key files are not available to CAD tools.")
    try:
        parent_fd = _open_directory(normalized.parent)
    except FileNotFoundError as exc:
        if must_exist:
            raise ValueError("Workspace path contains a missing directory component.") from exc
        return normalized
    except (NotADirectoryError, OSError) as exc:
        raise ValueError("Workspace path contains a missing or unsafe directory component.") from exc
    try:
        try:
            fd = os.open(normalized.name, _FILE_FLAGS, dir_fd=parent_fd)
        except FileNotFoundError:
            if must_exist:
                raise ValueError(f"Workspace file does not exist: {normalized}") from None
            return normalized
        except OSError as exc:
            raise ValueError("Workspace path contains a symlink or unsafe file.") from exc
        try:
            info = os.fstat(fd)
            if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                raise ValueError("Workspace path must be a regular file or directory.")
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)
    return normalized


def workspace_output_path(raw_path: str, *, suffix: str | None = None) -> Path:
    """Resolve a new workspace output path and safely create its parent."""
    target = workspace_path(raw_path)
    if suffix and target.suffix.lower() != suffix.lower():
        raise ValueError(f"Output path must end with {suffix}.")
    try:
        parent_fd = _open_directory(target.parent, create_missing=True)
    except (FileNotFoundError, NotADirectoryError, OSError) as exc:
        raise ValueError("Output path contains a missing or unsafe directory component.") from exc
    try:
        try:
            existing = os.stat(target.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISREG(existing.st_mode):
                raise ValueError("Output path already exists and is not a regular file.")
    finally:
        os.close(parent_fd)
    # Re-walk after creation so a concurrent directory-to-symlink swap fails
    # before a caller receives the path.
    return workspace_path(str(target))


class WorkspaceOutput:
    """Stage one generated file under a pinned workspace directory, then commit it safely."""

    def __init__(self, raw_path: str | Path, *, suffix: str | None = None, overwrite: bool = True):
        self.target = workspace_output_path(str(raw_path), suffix=suffix)
        self.overwrite = overwrite
        self._parent_fd = _open_directory(self.target.parent, create_missing=True)
        self._directory_name = f".openhands-output-{secrets.token_hex(12)}"
        self._directory_fd: int | None = None
        self._closed = False
        try:
            existing = os.stat(self.target.name, dir_fd=self._parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and not stat.S_ISREG(existing.st_mode):
            self.close()
            raise ValueError("Output path already exists and is not a regular file.")
        if existing is not None and not overwrite:
            self.close()
            raise FileExistsError(f"Output already exists: {self.target}")
        try:
            os.mkdir(self._directory_name, 0o700, dir_fd=self._parent_fd)
            self._directory_fd = os.open(self._directory_name, _DIRECTORY_FLAGS, dir_fd=self._parent_fd)
        except Exception:
            self.close()
            raise

    @property
    def path(self) -> Path:
        """A path through the pinned directory descriptor, usable by a child with pass_fds."""
        if self._directory_fd is None or self._closed:
            raise RuntimeError("Workspace output is closed.")
        return Path(f"/proc/self/fd/{self._directory_fd}/{self.target.name}")

    @property
    def pass_fds(self) -> tuple[int, ...]:
        if self._directory_fd is None or self._closed:
            raise RuntimeError("Workspace output is closed.")
        return (self._directory_fd,)

    def read_bytes(self) -> bytes:
        if self._directory_fd is None or self._closed:
            raise RuntimeError("Workspace output is closed.")
        fd = os.open(self.target.name, _FILE_FLAGS, dir_fd=self._directory_fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Generated workspace output is not a regular file.")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                return stream.read()
        finally:
            os.close(fd)

    def commit(self, *, mode: int = 0o664) -> None:
        """Atomically publish the staged regular file within the pinned parent directory."""
        if self._directory_fd is None or self._closed:
            raise RuntimeError("Workspace output is closed.")
        fd = os.open(self.target.name, _FILE_FLAGS, dir_fd=self._directory_fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Generated workspace output is not a regular file.")
            os.fchmod(fd, mode)
        finally:
            os.close(fd)
        if self.overwrite:
            os.replace(
                self.target.name, self.target.name,
                src_dir_fd=self._directory_fd, dst_dir_fd=self._parent_fd,
            )
        else:
            os.link(
                self.target.name, self.target.name,
                src_dir_fd=self._directory_fd, dst_dir_fd=self._parent_fd,
                follow_symlinks=False,
            )
            os.unlink(self.target.name, dir_fd=self._directory_fd)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._directory_fd is not None:
            try:
                os.unlink(self.target.name, dir_fd=self._directory_fd)
            except FileNotFoundError:
                pass
            os.close(self._directory_fd)
            self._directory_fd = None
        if self._parent_fd is not None:
            try:
                os.rmdir(self._directory_name, dir_fd=self._parent_fd)
            except FileNotFoundError:
                pass
            os.close(self._parent_fd)
            self._parent_fd = None

    def __enter__(self) -> "WorkspaceOutput":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()


def bounded_text(value: str, limit: int = 48_000) -> str:
    """Keep command output compact enough for a model context."""
    if len(value) <= limit:
        return value
    return value[:limit] + f"\n...[truncated; {len(value) - limit} characters omitted]"
