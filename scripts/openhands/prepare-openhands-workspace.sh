#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="$ROOT/.env"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "Missing .env; run ./install.sh first." >&2
    exit 1
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

workspace="${WORKSPACE_DIR:-$ROOT/workspace}"
if [[ "$workspace" != /* ]]; then
    workspace="$ROOT/$workspace"
fi
workspace="$(realpath -m "$workspace")"
root="$(realpath -e "$ROOT")"
host_home="$(getent passwd "$(id -un)" | cut -d: -f6)"
host_home="$(realpath -e "$host_home")"
if [[ ! -d "$workspace" ]]; then
    echo "OpenHands workspace does not exist: $workspace" >&2
    exit 1
fi
case "$workspace/" in
    "$root/"*) ;;
    *)
        echo "For safety, OpenHands workspaces must be inside the project directory ($root)." >&2
        exit 1
        ;;
esac

host_uid="$(id -u)"
host_gid="$(id -g)"
python3 - "$ENV_FILE" "$host_home" "$workspace" <<'PY'
import os
import sys
from pathlib import Path

env_file = Path(sys.argv[1])
values = {
    "OPENHANDS_HOST_HOME": sys.argv[2],
    "OPENHANDS_WORKSPACE_PATH": sys.argv[3],
    "OPENHANDS_UID": str(os.getuid()),
}
lines = env_file.read_text(encoding="utf-8").splitlines()
for key, value in values.items():
    prefix = key + "="
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if matches:
        lines[matches[-1]] = prefix + value
    else:
        lines.append(prefix + value)
env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
os.chmod(env_file, 0o600)
PY

OPENHANDS_UID="$host_uid"
if [[ "${OPENHANDS_UID:-$host_uid}" != "$host_uid" ]]; then
    echo "OPENHANDS_UID must match this user's UID ($host_uid) so host and container file ownership agree." >&2
    exit 1
fi
if [[ "${OPENHANDS_WORKSPACE_GID:-$host_gid}" != "$host_gid" ]]; then
    echo "OPENHANDS_WORKSPACE_GID must match this user's primary group ID ($host_gid)." >&2
    exit 1
fi

mkdir -p "$ROOT/runtime/openhands-npm-cache" "$ROOT/runtime/openhands-npm-global" "$ROOT/runtime/openhands-playwright-cache"
chgrp "$host_gid" "$ROOT/runtime/openhands-npm-cache" "$ROOT/runtime/openhands-npm-global" "$ROOT/runtime/openhands-playwright-cache"
chmod 2770 "$ROOT/runtime/openhands-npm-cache" "$ROOT/runtime/openhands-npm-global" "$ROOT/runtime/openhands-playwright-cache"
manifest="$ROOT/runtime/mcp-packages.json"
if [[ ! -e "$manifest" ]]; then
    printf '[]\n' > "$manifest"
fi
chgrp "$host_gid" "$manifest"
chmod 640 "$manifest"

find "$workspace" -xdev \
    \( -type d \( -name .git -o -name .venv -o -name __pycache__ -o -name node_modules -o -name models -o -name runtime -o -name build \) \
       -o -type f \( -name .env -o -name '.env.*' -o -name '*.pyc' \) \) -prune -o \
    \( -uid "$host_uid" -type d -exec chgrp "$host_gid" {} + -exec chmod g+rwx,g+s {} + \) -o \
    \( -uid "$host_uid" -type f -exec chgrp "$host_gid" {} + -exec chmod g+rw {} + \)

if [[ -f "$ROOT/.env" ]]; then
    chmod 600 "$ROOT/.env"
fi
