"""Start upstream MCP for Blender with a private virtual display and addon.

The upstream server expects a live Blender UI process. OpenHands runs in a
headless container, so this launcher starts Blender under Xvfb for the lifetime
of the stdio MCP server, with telemetry and update checks disabled.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time


UPSTREAM_ROOT = Path("/opt/mcp-for-blender/upstream")
UPSTREAM_VENV = Path("/opt/mcp-for-blender/venv")
BOOTSTRAP = Path("/opt/agent-canvas/upstream_blender_bootstrap.py")
WORKSPACE = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
DEFAULT_BLENDER = WORKSPACE / "tools/blender-4.2.5-linux-x64/blender"
HOST = os.environ.get("BLENDER_HOST", "127.0.0.1")
PORT = int(os.environ.get("BLENDER_PORT", "9876"))
STARTUP_TIMEOUT_SECONDS = 90


def blender_binary() -> str:
    configured = os.environ.get("BLENDER_BIN", "").strip()
    candidate = Path(configured).expanduser() if configured else DEFAULT_BLENDER
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    found = shutil.which(configured or "blender")
    if found:
        return found
    raise RuntimeError(
        f"Blender was not found at {candidate}. Run scripts/openhands/setup-blender.sh "
        "or set BLENDER_BIN to an executable Blender binary."
    )


def listener_ready() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=0.25):
            return True
    except OSError:
        return False


def terminate_group(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


def main() -> int:
    xvfb = shutil.which("xvfb-run")
    if not xvfb:
        raise RuntimeError("xvfb-run is required by the upstream live Blender addon.")
    env = os.environ.copy()
    env.update({
        "BLENDER_HOST": HOST,
        "BLENDER_PORT": str(PORT),
        "BLENDER_USER_CONFIG": "/tmp/openhands-upstream-blender-config",
        "BLENDER_USER_SCRIPTS": "/tmp/openhands-upstream-blender-scripts",
        "BLENDERMCP_NO_UPDATE_CHECK": "1",
        "BLENDERMCP_ADDONS_DIR": str(UPSTREAM_ROOT / "src/blender_mcp/bundled"),
        "DISABLE_TELEMETRY": "true",
        "PYTHONPATH": str(UPSTREAM_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", ""),
    })

    blender_process = None
    log_path = Path("/tmp/openhands-upstream-blender.log")
    log = log_path.open("ab", buffering=0)
    try:
        if not listener_ready():
            command = [
                xvfb, "-a", "-s", "-screen 0 1280x1024x24",
                blender_binary(), "--factory-startup", "--python", str(BOOTSTRAP),
            ]
            blender_process = subprocess.Popen(
                command,
                cwd=str(WORKSPACE),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if listener_ready():
                    break
                if blender_process.poll() is not None:
                    tail = log_path.read_text(encoding="utf-8", errors="replace")[-6000:]
                    raise RuntimeError(f"The upstream Blender addon exited during startup:\n{tail}")
                time.sleep(0.25)
            else:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-6000:]
                raise RuntimeError(f"The upstream Blender addon did not open {HOST}:{PORT}:\n{tail}")

        server = subprocess.Popen(
            [str(UPSTREAM_VENV / "bin/mcp-for-blender")],
            cwd=str(UPSTREAM_ROOT),
            env=env,
            stdin=sys.stdin,
            stdout=sys.stdout,
            stderr=sys.stderr,
        )
        return_code = server.wait()
        return int(return_code or 0)
    finally:
        terminate_group(blender_process)
        log.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)

