#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$ROOT/heretic/original"
VENV="$ROOT/.venv-heretic"
TORCH_INDEX="${HERETIC_TORCH_INDEX:-https://download.pytorch.org/whl/cu128}"

usage() {
    cat <<'EOF'
Usage:
  scripts/heretic.sh setup
  scripts/heretic.sh run MODEL_OR_HF_ID [Heretic options...]
  scripts/heretic.sh help

Set HERETIC_TORCH_INDEX to use a different PyTorch wheel index (default: CUDA 12.8).
EOF
}

setup() {
    command -v uv >/dev/null || { echo "uv is required; install it before setting up Heretic." >&2; exit 1; }
    [[ -f "$PROJECT/pyproject.toml" ]] || { echo "Missing Heretic source at $PROJECT." >&2; exit 1; }
    if [[ ! -x "$VENV/bin/python" ]]; then
        uv venv "$VENV" --python 3.12
    fi
    # Keep Heretic's research dependencies isolated from the stack's HF CLI venv.
    uv pip install --python "$VENV/bin/python" --index-url "$TORCH_INDEX" torch torchvision
    uv pip install --python "$VENV/bin/python" --no-deps -e "$PROJECT"
    uv pip install --python "$VENV/bin/python" \
        'accelerate~=1.15' 'bitsandbytes~=0.50' 'datasets~=5.0' 'huggingface-hub~=1.33' \
        'immutabledict~=4.3' 'ipython~=8.39' 'langdetect~=1.0' 'lm-eval[hf]~=0.4' \
        'numpy~=2.2' 'optuna~=5.0' 'peft~=0.21' 'psutil~=7.2' 'py-cpuinfo~=9.0' \
        'pydantic-settings~=2.15' 'questionary~=2.1' 'rich~=15.0' 'tomli-w~=1.2' \
        'tqdm~=4.70' 'transformers[kernels]~=5.18'
}

command="${1:-help}"
case "$command" in
    setup)
        setup
        ;;
    run)
        shift
        [[ $# -gt 0 ]] || { usage >&2; exit 2; }
        [[ -x "$VENV/bin/heretic" ]] || { echo "Heretic is not set up. Run scripts/heretic.sh setup first." >&2; exit 1; }
        export HF_HOME="${HF_HOME:-$ROOT/models/.heretic-cache}"
        cd "$ROOT"
        exec "$VENV/bin/heretic" "$@"
        ;;
    help|-h|--help)
        usage
        ;;
    *)
        echo "Unknown command: $command" >&2
        usage >&2
        exit 2
        ;;
esac
