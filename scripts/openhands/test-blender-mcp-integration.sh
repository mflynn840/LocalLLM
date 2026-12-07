#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORKSPACE_GID="$(stat -c '%g' "$ROOT")"

if [[ ! -f "$ROOT/.env" ]]; then
    echo "Missing $ROOT/.env. Start the OpenHands stack once before running this smoke test." >&2
    exit 2
fi

docker run --rm --network none --shm-size 512m --user 10001:10001 --group-add "$WORKSPACE_GID" \
    -v "$ROOT:/projects" \
    -e OPENHANDS_WORKSPACE_PATH=/projects \
    -e BLENDER_BIN=/projects/tools/blender-4.2.5-linux-x64/blender \
    --entrypoint /usr/local/bin/python \
    local-ai-openhands:1.43.0 /projects/scripts/openhands/test_local_blender_mcp.py

