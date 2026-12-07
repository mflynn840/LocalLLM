#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if ! docker image inspect local-ai-strata:qwen4-heretic-vision >/dev/null 2>&1; then
    bash "$ROOT/scripts/backend/build-strata-qwen4.sh"
fi

docker build \
    -f "$ROOT/scripts/backend/Dockerfile.strata-qwen4-q6" \
    -t local-ai-strata:qwen4-heretic-q6 \
    "$ROOT"
