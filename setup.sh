#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL="qwen4-35b-a3b-heretic"
QUANT="Q4_K_M"
context=""
dry_run=0

usage() {
    cat <<'EOF'
Usage:
  ./setup.sh [--context TOKENS] [--dry-run]

Install the default Qwen4-35B-A3B Heretic Q4_K_M model, persist it as the
default in .env, and start the Strata Docker backend with that model.

Options:
  --context TOKENS  Set the model context for this startup (default: CONTEXT_SIZE in .env)
  --dry-run         Show the actions and local model-file status without changing or starting anything
  -h, --help        Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --context)
            [[ $# -ge 2 ]] || { echo "--context requires a positive token count." >&2; exit 2; }
            context="$2"
            [[ "$context" =~ ^[1-9][0-9]*$ ]] || { echo "--context must be a positive integer." >&2; exit 2; }
            shift 2
            ;;
        --dry-run)
            dry_run=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ "$dry_run" == "1" ]]; then
    echo "Default model: $MODEL ($QUANT)"
    echo "Install command: $ROOT/install.sh --model $MODEL:$QUANT"
    start_args=(--mode backend --backend strata --model "$MODEL" --quant "$QUANT")
    [[ -n "$context" ]] && start_args+=(--context "$context")
    printf 'Start command:'
    printf ' %q' "$ROOT/start.sh" "${start_args[@]}"
    printf '\n'
    if model_path="$("$ROOT/scripts/models.sh" resolve "$MODEL" "$QUANT" 2>/dev/null)"; then
        echo "Local model file: present ($ROOT/models/$model_path)"
    else
        echo "Local model file: missing; install.sh will download it."
    fi
    exit 0
fi

echo "Installing and selecting $MODEL ($QUANT) as the default model..."
"$ROOT/install.sh" --model "$MODEL:$QUANT"

start_args=(--mode backend --backend strata --model "$MODEL" --quant "$QUANT")
[[ -n "$context" ]] && start_args+=(--context "$context")
exec "$ROOT/start.sh" "${start_args[@]}"
