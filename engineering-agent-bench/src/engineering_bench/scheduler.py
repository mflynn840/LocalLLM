"""Result-root and exclusive-device locks for local scheduling."""

from __future__ import annotations

import fcntl
import hashlib
import time
from pathlib import Path
from typing import IO


class ExclusiveScheduler:
    def __init__(self, root: Path, shared: bool = False):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / ".scheduler.lock"
        self.shared = shared
        self.file: IO[str] | None = None

    def acquire(self) -> None:
        stream = self.path.open("a+")
        try:
            fcntl.flock(
                stream.fileno(), (fcntl.LOCK_SH if self.shared else fcntl.LOCK_EX) | fcntl.LOCK_NB
            )
        except BlockingIOError as exc:
            stream.close()
            raise RuntimeError("another run holds the scheduler lock for this output root") from exc
        self.file = stream

    def release(self) -> None:
        if self.file is not None:
            fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
            self.file.close()
            self.file = None


class DeviceLocks:
    def __init__(self, root: Path, devices: list[str], cancel: Path | None = None):
        self.root = root / ".device-locks"
        self.root.mkdir(parents=True, exist_ok=True)
        self.devices = sorted(set(devices))
        self.cancel = cancel
        self.files: list[IO[str]] = []

    def acquire(self) -> None:
        try:
            for name in self.devices:
                path = self.root / (hashlib.sha256(name.encode()).hexdigest() + ".lock")
                stream = path.open("a+")
                self.files.append(stream)
                while True:
                    if self.cancel is not None and self.cancel.exists():
                        raise RuntimeError("cancelled while waiting for device access")
                    try:
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(0.1)
        except BaseException:
            self.release()
            raise

    def release(self) -> None:
        for stream in reversed(self.files):
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
            stream.close()
        self.files.clear()
