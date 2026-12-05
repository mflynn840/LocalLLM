#!/usr/bin/env bash
# Install into the existing persistent tool prefixes, then validate/register.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
mapfile -t python_packages < <(python3 -c 'import json; print("\n".join(json.load(open("config/openhands-mcp-stack.json"))["python"]))')
mapfile -t npm_packages < <(python3 -c 'import json; print("\n".join(json.load(open("config/openhands-mcp-stack.json"))["npm"]))')
for package in "${python_packages[@]}"; do
    docker compose --profile openhands exec -T openhands uv tool install "$package" \
        --override "${OPENHANDS_WORKSPACE_PATH:-/projects}/config/openhands-mcp-overrides.txt"
done
for package in "${npm_packages[@]}"; do
    MCP_SKIP_CONFIG=1 bash "$ROOT/scripts/mcp.sh" install "$package"
done
docker compose --profile openhands exec -T openhands python - < "$ROOT/scripts/openhands/configure-openhands-mcp.py"
