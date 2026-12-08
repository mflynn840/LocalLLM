#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TASK_ID="${1:-}"
[[ -n "$TASK_ID" ]] || { echo "Usage: $0 TASK_ID [bench run options]" >&2; exit 2; }
shift

command -v codex >/dev/null || { echo "Codex CLI is not installed." >&2; exit 1; }
if [[ -z "${LITELLM_API_KEY:-}" ]]; then
    echo "LITELLM_API_KEY must be exported for the configured Codex LiteLLM provider." >&2
    exit 1
fi

cd "$ROOT"
uv run bench tasks validate "$TASK_ID"
exec uv run bench run --model codex_host --task "$TASK_ID" --agent codex \
    --backend local --profile codex_productivity "$@"
