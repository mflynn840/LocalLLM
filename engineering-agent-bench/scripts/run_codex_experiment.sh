#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${1:-configs/experiments/codex_reliability_reasoning_suite.yaml}"

command -v codex >/dev/null || { echo "Codex CLI is not installed." >&2; exit 1; }
if [[ -z "${LITELLM_API_KEY:-}" ]]; then
    echo "LITELLM_API_KEY must be exported for the configured Codex LiteLLM provider." >&2
    exit 1
fi

cd "$ROOT"
docker build --tag local-ai-bench-codex:1.0 docker/codex
bash tasks/10_paper_implementation/environment/setup.sh
bash tasks/13_lockfree_spsc/environment/setup.sh
exec uv run bench experiment run "$CONFIG"
