"""Local session evidence, output artifacts and exclusive resume protection.

This module deliberately records tool metadata rather than task/source content
in the public event journal. Full observations live in private artifact files.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".checkpoint-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, default=str)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)


@contextlib.contextmanager
def session_lock(state: Path, session_id):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = state / (session_id.hex + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("This session is already running; pause it before resuming.") from None
        yield
    finally:
        os.close(fd)


class EvidenceJournal:
    def __init__(self, directory: Path, secrets=(), threshold: int = 4096):
        self.directory = directory
        self.artifacts = directory / "artifacts"
        self.artifacts.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.secrets = sorted({s for s in secrets if s and len(s) >= 4}, key=len, reverse=True)
        self.threshold = threshold
        self.started = time.monotonic()
        self.actions = {}
        self.counts = {}

    def redact(self, text: str) -> str:
        for secret in self.secrets:
            text = text.replace(secret, "[REDACTED]")
        text = re.sub(r"(?i)(authorization|api[_-]?key|token|password)([\"' :=]+)([^\s\"',}]+)",
                      r"\1\2[REDACTED]", text)
        return text

    def __call__(self, event):
        kind = type(event).__name__
        self.counts[kind] = self.counts.get(kind, 0) + 1
        row = {"type": kind, "event_id": str(getattr(event, "id", "")),
               "seconds": round(time.monotonic() - self.started, 6)}
        tool = getattr(event, "tool_name", None)
        if tool:
            row["tool"] = tool
        call_id = getattr(event, "tool_call_id", None)
        if call_id:
            row["call_id"] = call_id
        if kind == "ActionEvent":
            self.actions[call_id] = time.monotonic()
        observation = getattr(event, "observation", None)
        if observation is not None:
            row["is_error"] = bool(getattr(observation, "is_error", False))
            if call_id in self.actions:
                row["tool_seconds"] = round(time.monotonic() - self.actions.pop(call_id), 6)
            content = self.redact(str(observation))
            raw = content.encode("utf-8")
            row["bytes"] = len(raw)
            if len(raw) > self.threshold:
                digest = hashlib.sha256(raw).hexdigest()
                path = self.artifacts / (digest + ".txt")
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600) if not path.exists() else None
                if fd is not None:
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(raw)
                row["artifact"] = path.name
                row["sha256"] = digest
        fd = os.open(self.directory / "events.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")

    def read(self, digest: str, start: int = 1, lines: int = 100):
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or start < 1 or not 1 <= lines <= 300:
            raise ValueError("Use a SHA256 artifact ID, positive start line and 1-300 lines.")
        path = self.artifacts / (digest + ".txt")
        if path.is_symlink():
            raise ValueError("Artifact symlinks are not allowed.")
        import itertools
        with path.open(encoding="utf-8", errors="replace") as stream:
            return "".join(line[:4096] for line in itertools.islice(stream, start - 1, start - 1 + lines))[:32768]


class RepairBudget:
    """Pause after consecutive rejected calls; a successful result resets it."""
    def __init__(self, limit=3):
        self.limit = limit
        self.consecutive = 0
        self.exhausted = False
        self.pause = None

    def __call__(self, event):
        kind = type(event).__name__
        if kind == "AgentErrorEvent":
            self.consecutive += 1
        elif kind == "ObservationEvent":
            if getattr(event.observation, "is_error", False):
                self.consecutive += 1
            else:
                self.consecutive = 0
        if not self.exhausted and self.consecutive >= self.limit:
            self.exhausted = True
            if self.pause:
                self.pause()
