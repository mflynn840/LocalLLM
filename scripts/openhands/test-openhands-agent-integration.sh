#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

docker compose --profile openhands exec -T \
    -e OPENHANDS_LIVE_AGENT_TESTS=1 \
    openhands sh -lc 'cd "$OPENHANDS_WORKSPACE_PATH" && exec python tests/integration/test_openhands_live_agent.py -v'
