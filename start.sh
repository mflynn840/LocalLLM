#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

requested_mode="${MODE:-backend}"
forwarded=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)
            [[ $# -ge 2 ]] || { echo "--mode requires backend or client." >&2; exit 2; }
            requested_mode="$2"
            shift 2
            ;;
        *) forwarded+=("$1"); shift ;;
    esac
done

set -- "${forwarded[@]}"
if [[ "$requested_mode" == "client" ]]; then
    exec "$ROOT/client/start.sh" "$@"
elif [[ "$requested_mode" != "backend" ]]; then
    echo "--mode must be backend or client." >&2
    exit 2
fi

if [[ -f "$ROOT/.env" ]]; then
    bash "$ROOT/scripts/backend/repair-env.sh" "$ROOT/.env"
    set -a
    # shellcheck disable=SC1090
    . "$ROOT/.env"
    set +a
fi

backend="${BACKEND:-strata}"
agent="${AGENT:-openhands}"
model="${MODEL:-${DEFAULT_MODEL:-qwen4-35b-a3b-heretic}}"
quant_explicit=0
if [[ -n "${QUANT:-}" ]]; then
    quant="$QUANT"
    quant_explicit=1
elif [[ -n "${MODEL:-}" ]]; then
    quant=""
else
    quant="${DEFAULT_QUANT-Q4_K_M}"
fi
context="${CONTEXT_SIZE_OVERRIDE:-}"
web_search=""
sandbox_level=""

usage() {
    cat <<'EOF'
Usage:
  ./start.sh [--mode backend|client] [--backend basalt|strata|cuda|metal|llama.cpp|openrouter] [--agent openhands|opencode]
             [--model ALIAS] [--quant QUANT] [--context TOKENS]
             [--web-search|--no-web-search] [--sandbox-level restricted|read-only|read-write|full-control|project|networked]

Defaults: Strata, OpenHands, and DEFAULT_MODEL/DEFAULT_QUANT from .env. `cuda` and `metal` are llama.cpp backends. Basalt uses IQ4_XS for Qwen4 unless --quant is set.
OpenRouter prompts once for its API key when OPENROUTER_API_KEY is not already stored in the mode-0600 .env file.
Deployment mode defaults to backend. Use --mode client to start the portable local agent.
Local web search is enabled by default; use --no-web-search to disable it.
Sandbox defaults to OPENHANDS_SANDBOX_LEVEL from .env (full-control if unset).
EOF
}

save_openrouter_secret() {
    local token="${OPENROUTER_API_KEY:-}"
    if [[ -z "$token" ]]; then
        read -r -s -p "OpenRouter API key: " token
        printf '\n' >&2
    fi
    [[ -n "$token" ]] || { echo "An OpenRouter API key is required." >&2; exit 2; }
    [[ "$token" != *$'\n'* && "$token" != *$'\r'* ]] || { echo "OpenRouter API key is invalid." >&2; exit 2; }
    [[ -f "$ROOT/.env" ]] || (umask 077 && cp "$ROOT/.env.example" "$ROOT/.env")
    OPENROUTER_SECRET="$token" python3 - "$ROOT/.env" <<'PY'
import os
import shlex
from pathlib import Path

path = Path(__import__("sys").argv[1])
token = os.environ["OPENROUTER_SECRET"]
lines = path.read_text(encoding="utf-8").splitlines()
prefix = "OPENROUTER_API_KEY="
updated = False
for index, line in enumerate(lines):
    if line.startswith(prefix):
        lines[index] = prefix + shlex.quote(token)
        updated = True
if not updated:
    lines.append(prefix + shlex.quote(token))
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
os.chmod(path, 0o600)
PY
    unset token OPENROUTER_SECRET
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --backend)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            backend="$2"
            shift 2
            ;;
        --agent)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            agent="$2"
            shift 2
            ;;
        --model)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            model="$2"
            if [[ "$quant_explicit" == "0" ]]; then
                quant=""
            fi
            shift 2
            ;;
        --quant)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            quant="$2"
            quant_explicit=1
            shift 2
            ;;
        --context)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            context="$2"
            shift 2
            ;;
        --web-search)
            web_search=1
            shift
            ;;
        --no-web-search)
            web_search=0
            shift
            ;;
        --sandbox-level)
            [[ $# -ge 2 ]] || { usage >&2; exit 2; }
            sandbox_level="$2"
            shift 2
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

case "$backend" in
    llama.cpp|llama-cpp|llamacpp) backend="cuda" ;;
esac

if [[ "$backend" == "basalt" && "$quant_explicit" == "0" && "$model" == "qwen4-35b-a3b-heretic" ]]; then
    quant="IQ4_XS"
fi

if [[ "$backend" == "openrouter" ]]; then
    if [[ -z "${MODEL:-}" && "$model" == "${DEFAULT_MODEL:-qwen4-35b-a3b-heretic}" ]]; then
        model="${OPENROUTER_DEFAULT_MODEL:-openrouter/auto}"
    fi
    quant=""
    save_openrouter_secret
fi

if [[ "$agent" == "opencode" ]] && ! command -v opencode >/dev/null 2>&1; then
    echo "OpenCode CLI is not installed. Install it while online with: npm install -g @opencode/cli" >&2
    exit 1
fi

args=(--backend "$backend" --agent "$agent" --model "$model")
[[ -n "$quant" ]] && args+=(--quant "$quant")
[[ -n "$context" ]] && args+=(--context "$context")
[[ "$web_search" == "1" ]] && args+=(--web-search)
[[ "$web_search" == "0" ]] && args+=(--no-web-search)
[[ -n "$sandbox_level" ]] && args+=(--sandbox-level "$sandbox_level")
"$ROOT/scripts/stack.sh" up "${args[@]}"

if [[ -f "$ROOT/.env" ]]; then
    set -a
    # shellcheck disable=SC1090
    . "$ROOT/.env"
    set +a
fi
web_search="${web_search:-${WEB_SEARCH_ENABLED:-true}}"

cat <<EOF

Getting started:
  OpenHands:   http://localhost:${OPENHANDS_PORT:-8000}/canvas
  Open WebUI:  http://localhost:${OPEN_WEBUI_PORT:-3000}
  User signup: ${BACKEND_PUBLIC_URL:-http://localhost:${LITELLM_PORT:-4000}}/register
  Workspace:   ${WORKSPACE_DIR:-$ROOT/workspace} (OpenHands working directory; also mounted at /projects)
  Give OpenHands a small task, review its plan and changes, then ask it to test.

Download and switch models:
  ./scripts/models.sh list
  ./scripts/models.sh download --model qwen3-coder-30b-a3b:Q3_K_M
  ./start.sh --model qwen3-coder-30b-a3b --quant Q3_K_M

Switch coding agents:
  ./start.sh --agent opencode
  cd /path/to/your/project && "$ROOT/scripts/code.sh"
  ./start.sh --agent openhands
EOF

if [[ "${web_search,,}" == "true" || "$web_search" == "1" || "${web_search,,}" == "yes" || "${web_search,,}" == "on" ]]; then
    cat <<'EOF'

Web search and local MCP tools are enabled by default.
EOF
fi
