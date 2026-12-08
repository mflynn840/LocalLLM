#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ $# -gt 0 && -f "$ROOT/$1" ]]; then
    set -- "$ROOT/$1" "${@:2}"
fi
exec "$ROOT/engineering-agent-bench/scripts/run_codex_experiment.sh" "$@"
