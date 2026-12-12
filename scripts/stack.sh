#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$ROOT/runtime"
PID_FILE="$RUNTIME_DIR/llama-server.pid"
MODE_FILE="$RUNTIME_DIR/active-agent"
UNREAL_MCP_BRIDGE_PID_FILE="$RUNTIME_DIR/unreal-mcp-wsl-bridge.pid"

usage() {
    cat <<'EOF'
Usage:
  scripts/stack.sh preload
  scripts/stack.sh up --backend basalt|strata|cuda|metal|llama.cpp|openrouter --agent openhands|opencode --model ALIAS [--quant QUANT] [--context TOKENS] [--gpu-layers N] [--web-search|--no-web-search] [--sandbox-level restricted|read-only|read-write|full-control|project|networked]
  scripts/stack.sh status
  scripts/stack.sh down

Examples:
  scripts/stack.sh up --backend basalt --agent openhands --model qwen3.8-flash-next --quant IQ3_XXS
  scripts/stack.sh up --backend strata --agent openhands --model qwen3.8-flash-next --quant IQ3_XXS
  scripts/stack.sh up --backend cuda --agent opencode --model gemma-4-12b
  scripts/stack.sh up --backend cuda --agent openhands --model gemma-4-12b --sandbox-level networked
  ./start.sh --backend openrouter --model anthropic/claude-sonnet-4
EOF
}

ensure_env() {
    if [[ ! -f "$ROOT/.env" ]]; then
        (umask 077 && cp "$ROOT/.env.example" "$ROOT/.env")
        echo "Created .env from .env.example."
    fi
    # Auto-detect LAN IP for BACKEND_PUBLIC_URL when it is missing or still a placeholder.
    lan_ip=""
    if ! grep -qE '^BACKEND_PUBLIC_URL=http://[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+:' "$ROOT/.env" 2>/dev/null; then
        lan_ip="$(bash "$ROOT/scripts/backend/detect-lan-ip.sh" 2>/dev/null || true)"
    fi
    python3 - "$ROOT/.env" "$lan_ip" <<'PY'
import os
import ipaddress
import secrets
import sys
from pathlib import Path

path = Path(sys.argv[1])
lan_ip = sys.argv[2]
lines = path.read_text(encoding="utf-8").splitlines()
values = {
    line.split("=", 1)[0]: line.split("=", 1)[1]
    for line in lines
    if "=" in line and not line.lstrip().startswith("#")
}
placeholders = {
    "LITELLM_MASTER_KEY": {"sk-local-dev-change-me", "generate-with-install", "local-no-auth"},
    "LLAMA_API_KEY": {"local-no-auth"},
    "SEARXNG_SECRET": {"generate-with-install"},
    "WEB_LOADER_API_KEY": {"generate-with-install"},
}
for name in (
    "LITELLM_MASTER_KEY", "LOCAL_BACKEND_API_KEY", "LLAMA_API_KEY",
    "LITELLM_DB_PASSWORD", "LITELLM_SALT_KEY", "MODEL_SIGNUP_CODE",
    "WEBUI_ADMIN_PASSWORD", "WEBUI_SECRET_KEY", "SEARXNG_SECRET", "WEB_LOADER_API_KEY",
):
    value = values.get(name, "").strip().strip("\"'")
    if value and value not in placeholders.get(name, {"generate-with-install"}):
        continue
    value = ("sk-" if name == "LITELLM_MASTER_KEY" else "") + secrets.token_urlsafe(32)
    prefix = name + "="
    indices = [index for index, line in enumerate(lines) if line.startswith(prefix)]
    if indices:
        lines[indices[-1]] = prefix + value
    else:
        lines.append(prefix + value)
for name, default in (
    ("BACKEND_BIND_ADDRESS", "127.0.0.1"),
    ("OPENHANDS_BIND_ADDRESS", "127.0.0.1"),
    ("ALLOW_LAN_EXPOSURE", "false"),
):
    prefix = name + "="
    if not any(line.startswith(prefix) for line in lines):
        lines.append(prefix + default)
# Auto-set BACKEND_PUBLIC_URL when missing or still a placeholder.
litellm_port = values.get("LITELLM_PORT", "4000").strip().strip("\"'" )
backend_bind = values.get("BACKEND_BIND_ADDRESS", "127.0.0.1").strip().strip("\"'")
allow_lan = values.get("ALLOW_LAN_EXPOSURE", "false").strip().strip("\"'").lower() in {"1", "true", "yes", "on"}
try:
    bind_is_loopback = ipaddress.ip_address(backend_bind).is_loopback
except ValueError:
    bind_is_loopback = backend_bind.lower() == "localhost"
use_lan_url = allow_lan and not bind_is_loopback
public_prefix = "BACKEND_PUBLIC_URL="
has_public = any(line.startswith(public_prefix) for line in lines)
public_value = values.get("BACKEND_PUBLIC_URL", "").strip().strip("\"'")
if (
    not has_public
    or "<BACKEND_LAN_IP>" in public_value
    or (use_lan_url and "localhost" in public_value)
    or (not use_lan_url and lan_ip and f"http://{lan_ip}:" in public_value)
):
    public_url = f"http://{lan_ip}:{litellm_port}" if use_lan_url and lan_ip else f"http://localhost:{litellm_port}"
    if has_public:
        lines = [
            public_prefix + public_url if line.startswith(public_prefix) else line
            for line in lines
        ]
    else:
        lines.append(public_prefix + public_url)
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
os.chmod(path, 0o600)
PY
}

validate_runtime_env() {
    set -a
    # shellcheck disable=SC1090
    . "$ROOT/.env"
    set +a
    python3 - <<'PY'
import ipaddress
import os

key = os.environ.get("LITELLM_MASTER_KEY", "").strip()
if key in {"", "sk-local-dev-change-me", "generate-with-install", "local-no-auth"} or len(key) < 32:
    raise SystemExit("LITELLM_MASTER_KEY must be a generated secret of at least 32 characters.")

allow_lan = os.environ.get("ALLOW_LAN_EXPOSURE", "false").lower() in {"1", "true", "yes", "on"}
for name in ("BACKEND_BIND_ADDRESS", "OPENHANDS_BIND_ADDRESS"):
    bind = os.environ.get(name, "127.0.0.1").strip()
    try:
        is_loopback = ipaddress.ip_address(bind).is_loopback
    except ValueError:
        is_loopback = bind.lower() == "localhost"
    if not is_loopback and not allow_lan:
        raise SystemExit(f"{name} must stay on loopback unless ALLOW_LAN_EXPOSURE=true.")
PY
}

ensure_game_asset_vault() {
    python3 - "$ROOT" <<'PY'
import os
import stat
import sys
from pathlib import Path

root = Path(sys.argv[1])
configured = Path(os.environ.get("GAME_ASSET_VAULT_PATH", "./runtime/game-development")).expanduser()
vault = (configured if configured.is_absolute() else root / configured).resolve()
created = not vault.exists()
vault.mkdir(parents=True, exist_ok=True)
if not vault.is_dir():
    raise SystemExit(f"GAME_ASSET_VAULT_PATH is not a directory: {vault}")

uid = int(os.environ.get("OPENHANDS_UID", "1000"))
gid = int(os.environ.get("OPENHANDS_WORKSPACE_GID", "1000"))
st = vault.stat()
mode = stat.S_IMODE(st.st_mode)
if os.geteuid() == 0 and created:
    os.chown(vault, uid, gid)
    st = vault.stat()
    mode = stat.S_IMODE(st.st_mode)
if os.geteuid() == uid:
    writable = os.access(vault, os.W_OK | os.X_OK)
else:
    writable = ((st.st_uid == uid and mode & 0o200 and mode & 0o100)
                or (st.st_gid == gid and mode & 0o020 and mode & 0o010)
                or (mode & 0o002 and mode & 0o001))
if not writable:
    raise SystemExit(
        f"Asset vault {vault} must be writable/traversable by OpenHands UID {uid} or GID {gid}. "
        "Adjust ownership/permissions for this directory; existing vault contents are not changed."
    )
PY
}

start_unreal_mcp_bridge() {
    case "${OPENHANDS_UNREAL_MCP_ENABLED:-false,,}" in
        1|true|yes|on) ;;
        *) return 0 ;;
    esac
    local port="${OPENHANDS_UNREAL_EDITOR_PORT:-8001}" pid command_line
    [[ "$port" =~ ^[0-9]+$ ]] && (( port >= 1 && port <= 65535 && port != 8000 )) || {
        echo "OPENHANDS_UNREAL_EDITOR_PORT must be 1-65535 and cannot be 8000 (the stack ingress port)." >&2
        return 1
    }
    mkdir -p "$RUNTIME_DIR/openhands-host"
    if [[ -f "$UNREAL_MCP_BRIDGE_PID_FILE" ]]; then
        pid="$(<"$UNREAL_MCP_BRIDGE_PID_FILE")"
        if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
            command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
            if [[ "$command_line" == *unreal_mcp_wsl_bridge.py* ]]; then
                return 0
            fi
            echo "Refusing to reuse Unreal MCP bridge PID $pid; it belongs to another command." >&2
            return 1
        fi
        rm -f "$UNREAL_MCP_BRIDGE_PID_FILE"
    fi
    nohup python3 -u "$ROOT/scripts/openhands/unreal_mcp_wsl_bridge.py" \
        --socket "$RUNTIME_DIR/openhands-host/unreal-mcp.sock" --port "$port" \
        >"$RUNTIME_DIR/unreal-mcp-wsl-bridge.log" 2>&1 </dev/null &
    pid=$!
    printf '%s\n' "$pid" >"$UNREAL_MCP_BRIDGE_PID_FILE"
    for _ in {1..50}; do
        if [[ -S "$RUNTIME_DIR/openhands-host/unreal-mcp.sock" ]] && kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
        sleep 0.1
    done
    echo "Unreal MCP WSL relay failed; inspect $RUNTIME_DIR/unreal-mcp-wsl-bridge.log." >&2
    return 1
}

stop_unreal_mcp_bridge() {
    [[ -f "$UNREAL_MCP_BRIDGE_PID_FILE" ]] || return 0
    local pid command_line
    pid="$(<"$UNREAL_MCP_BRIDGE_PID_FILE")"
    if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$UNREAL_MCP_BRIDGE_PID_FILE"
        return 0
    fi
    command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    if [[ "$command_line" != *unreal_mcp_wsl_bridge.py* ]]; then
        echo "Not stopping PID $pid: it is no longer the recorded Unreal MCP relay." >&2
        return 1
    fi
    kill "$pid"
    for _ in {1..50}; do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.1
    done
    if kill -0 "$pid" 2>/dev/null; then
        echo "Unreal MCP relay PID $pid did not stop cleanly." >&2
        return 1
    fi
    rm -f "$UNREAL_MCP_BRIDGE_PID_FILE" "$RUNTIME_DIR/openhands-host/unreal-mcp.sock"
}

stop_local_model() {
    [[ -f "$PID_FILE" ]] || return 0
    local pid command_line
    pid="$(<"$PID_FILE")"
    if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$PID_FILE"
        return 0
    fi
    if ! command_line="$(ps -p "$pid" -o command= 2>/dev/null)"; then
        echo "Could not verify PID $pid; leaving it running and keeping its PID file." >&2
        return 1
    fi
    if [[ "$command_line" == *llama-server* ]]; then
        kill "$pid"
    else
        echo "Not stopping PID $pid: it is no longer the recorded llama-server process." >&2
    fi
    rm -f "$PID_FILE"
}

stop_cuda_model() {
    local running
    running="$(docker compose --env-file "$ROOT/.env" --profile cuda ps --status running --services)"
    if printf '%s\n' "$running" | grep -qx llama-server; then
        docker compose --env-file "$ROOT/.env" --profile cuda stop llama-server
    fi
}

stop_container_model_servers() {
    docker compose --env-file "$ROOT/.env" \
        --profile cuda --profile basalt --profile strata \
        stop llama-server basalt-server strata-server strata-tokenizer-proxy >/dev/null 2>&1 || true
}

check_agent_lock() {
    if [[ -d "$RUNTIME_DIR/opencode.lock" ]]; then
        local pid command_line
        if [[ -f "$RUNTIME_DIR/opencode.lock/pid" ]]; then
            pid="$(<"$RUNTIME_DIR/opencode.lock/pid")"
            if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
                if ! command_line="$(ps -p "$pid" -o command= 2>/dev/null)"; then
                    echo "Could not verify the OpenCode lock PID $pid; leaving the lock intact." >&2
                    exit 1
                fi
                if [[ "$command_line" == *scripts/code.sh* ]]; then
                    echo "OpenCode is currently running in this workspace. Wait for it to exit before switching agents." >&2
                    exit 1
                fi
            fi
        fi
        rm -f "$RUNTIME_DIR/opencode.lock/pid"
        rmdir "$RUNTIME_DIR/opencode.lock"
    fi
}

preload() {
    ensure_env
    docker compose --env-file "$ROOT/.env" pull litellm litellm-db open-webui qdrant embedding-server
    docker compose --env-file "$ROOT/.env" build ingress memory-mcp repo-context-mcp file-edit-mcp web-search-mcp web-loader model-portal
    docker compose --env-file "$ROOT/.env" --profile openhands build openhands
    set -a
    # shellcheck disable=SC1090
    . "$ROOT/.env"
    set +a
    docker compose --env-file "$ROOT/.env" --profile cuda pull llama-server
    if ! docker image inspect local-ai-strata:qwen4-heretic-vision >/dev/null 2>&1; then
        bash "$ROOT/scripts/backend/build-strata-qwen4.sh"
    fi
    docker compose --env-file "$ROOT/.env" --profile basalt build basalt-server
    docker compose --env-file "$ROOT/.env" --profile web-search pull searxng
    docker compose --env-file "$ROOT/.env" --profile mcp-install pull mcp-installer
}

up() {
    local backend="" agent="" model="" quant="" context="" gpu_layers="auto" web_search="" sandbox_level=""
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
                shift 2
                ;;
            --quant)
                [[ $# -ge 2 ]] || { usage >&2; exit 2; }
                quant="$2"
                shift 2
                ;;
            --context)
                [[ $# -ge 2 ]] || { usage >&2; exit 2; }
                context="$2"
                shift 2
                ;;
            --gpu-layers)
                [[ $# -ge 2 ]] || { usage >&2; exit 2; }
                gpu_layers="$2"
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
                return 0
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
    [[ "$backend" == "basalt" || "$backend" == "strata" || "$backend" == "metal" || "$backend" == "cuda" || "$backend" == "openrouter" ]] || {
        echo "--backend must be basalt, strata, cuda, metal, llama.cpp, or openrouter." >&2
        exit 2
    }
    [[ "$agent" == "openhands" || "$agent" == "opencode" ]] || {
        echo "--agent must be openhands or opencode." >&2
        exit 2
    }
    [[ -n "$model" ]] || {
        echo "--model is required." >&2
        exit 2
    }
    if [[ "$backend" == "openrouter" && "$model" != "openrouter/auto" && "$model" != */* ]]; then
        echo "OpenRouter models must use provider/model syntax, for example anthropic/claude-sonnet-4." >&2
        exit 2
    fi
    if [[ "$backend" == "basalt" ]]; then
        if [[ "$model" == "qwen4-35b-a3b-heretic" ]]; then
            quant="${quant:-IQ4_XS}"
        else
            quant="${quant:-IQ3_XXS}"
        fi
        [[ ( "$model" == "qwen3.8-flash-next" && "$quant" == "IQ3_XXS" ) || ( "$model" == "qwen4-35b-a3b-heretic" && "$quant" == "IQ4_XS" ) ]] || {
            echo "Basalt in this stack supports qwen3.8-flash-next:IQ3_XXS and qwen4-35b-a3b-heretic:IQ4_XS; it cannot load $model:$quant." >&2
            exit 2
        }
    elif [[ "$backend" == "strata" ]]; then
        quant="${quant:-${DEFAULT_QUANT:-Q6_K}}"
        [[ ( "$model" == "qwen3.8-flash-next" && "$quant" == "IQ3_XXS" ) || ( "$model" == "qwen4-35b-a3b-heretic" && ( "$quant" == "Q6_K" || "$quant" == "Q4_K_M" ) ) ]] || {
            echo "Strata in this stack supports qwen3.8-flash-next:IQ3_XXS and qwen4-35b-a3b-heretic:Q6_K or Q4_K_M; it cannot load $model:$quant." >&2
            exit 2
        }
    fi
    check_agent_lock
    ensure_env
    validate_runtime_env
    mkdir -p "$RUNTIME_DIR"
    set -a
    # shellcheck disable=SC1090
    . "$ROOT/.env"
    set +a
    if [[ "$agent" == "openhands" ]]; then
        ensure_game_asset_vault
        start_unreal_mcp_bridge
    fi
    if [[ "$backend" == "openrouter" && -z "${OPENROUTER_API_KEY:-}" ]]; then
        echo "OPENROUTER_API_KEY is required; launch through ./start.sh to enter and store it securely." >&2
        exit 2
    fi
    if [[ "$backend" == "openrouter" ]]; then
        export OPENROUTER_EGRESS_ISOLATED=false
    else
        export OPENROUTER_EGRESS_ISOLATED=true
    fi
    context="${context:-${CONTEXT_SIZE:-8192}}"
    sandbox_level="${sandbox_level:-${OPENHANDS_SANDBOX_LEVEL:-full-control}}"
    case "$sandbox_level" in
        restricted)
            export OPENHANDS_WORKSPACE_MODE=ro
            export OPENHANDS_EGRESS_ISOLATED=true
            export OPENHANDS_ALLOW_COMMANDS=false
            export OPENHANDS_READ_ONLY_ROOT=true
            ;;
        read-only)
            export OPENHANDS_WORKSPACE_MODE=ro
            export OPENHANDS_EGRESS_ISOLATED=true
            export OPENHANDS_ALLOW_COMMANDS=false
            export OPENHANDS_READ_ONLY_ROOT=false
            ;;
        read-write|project)
            export OPENHANDS_WORKSPACE_MODE=rw
            export OPENHANDS_EGRESS_ISOLATED=true
            export OPENHANDS_ALLOW_COMMANDS=false
            export OPENHANDS_READ_ONLY_ROOT=false
            ;;
        full-control|networked)
            export OPENHANDS_WORKSPACE_MODE=rw
            export OPENHANDS_EGRESS_ISOLATED=false
            export OPENHANDS_ALLOW_COMMANDS=true
            export OPENHANDS_READ_ONLY_ROOT=false
            ;;
        *)
            echo "--sandbox-level must be restricted, read-only, read-write, or full-control (project and networked are aliases)." >&2
            exit 2
            ;;
    esac
    export OPENHANDS_SANDBOX_LEVEL="$sandbox_level"
    export OPENHANDS_HOST_TERMINAL_ENABLED=false
    if [[ "$agent" == "openhands" && ( "$sandbox_level" == "full-control" || "$sandbox_level" == "networked" ) ]]; then
        bash "$ROOT/scripts/openhands/openhands-host-terminal.sh" "${OPENHANDS_WORKSPACE_PATH:-$ROOT}" start
        export OPENHANDS_HOST_TERMINAL_ENABLED=true
    else
        bash "$ROOT/scripts/openhands/openhands-host-terminal.sh" "${OPENHANDS_WORKSPACE_PATH:-$ROOT}" stop
    fi
    if [[ -z "$web_search" ]]; then
        local configured_web_search="${WEB_SEARCH_ENABLED:-true}"
        case "${configured_web_search,,}" in
            true|1|yes|on) web_search=1 ;;
            false|0|no|off) web_search=0 ;;
            *)
                echo "WEB_SEARCH_ENABLED must be true or false." >&2
                exit 2
                ;;
        esac
    fi

    local embedding_model="$ROOT/models/bge-small-en-v1.5/bge-small-en-v1.5-f16.gguf"
    if [[ ! -f "$embedding_model" ]]; then
        echo "Missing local embedding model: $embedding_model" >&2
        echo "Run ./install.sh or download it with scripts/models.sh before starting the stack." >&2
        exit 1
    fi

    local model_path="" openrouter_catalog="" openrouter_default_model=""
    if [[ "$backend" == "openrouter" ]]; then
        openrouter_catalog="$ROOT/runtime/openrouter-models.json"
        openrouter_default_model="${model#openrouter/}"
        python3 "$ROOT/scripts/models/prepare-openrouter-catalog.py" --output "$openrouter_catalog"
    else
        model_path="$("$ROOT/scripts/models.sh" resolve "$model" "$quant")"
    fi
    if [[ "$backend" == "strata" ]] && ! docker image inspect local-ai-strata:qwen4-heretic-q6 >/dev/null 2>&1; then
        # Build the Q6-compatible overlay while the currently serving model is
        # still up; the existing Q4 image remains available as the rollback.
        bash "$ROOT/scripts/backend/build-strata-qwen4-q6.sh"
    fi
    export MODEL_PATH="$model_path"
    # Compose's Strata service uses these values to mount the same model and
    # quantization selected by this startup. Compose itself keeps Qwen4 as its
    # fallback so a direct `docker compose --profile strata up` is usable too.
    export STRATA_MODEL_PATH="$model_path"
    export STRATA_MODEL_QUANT="$quant"
    export CONTEXT_SIZE="$context"
    export GPU_LAYERS="$gpu_layers"
    export LLAMA_API_BASE
    export LOCAL_MODEL_ALIAS="$model"
    export OPENWEBUI_DEFAULT_MODEL_ID="$model"
    export OPENHANDS_DEFAULT_MODEL_ID=litellm_proxy/local-model
    export OPENHANDS_DEFAULT_MODEL_ALIAS="$model"

    local single_model_args=() webui_model_args=()
    if [[ "$backend" == "openrouter" ]]; then
        single_model_args=()
        webui_model_args=()
        # OpenRouter reasoning models can spend far more than the local
        # 500-second / 4k-output defaults thinking before returning a tool call
        # or final answer. Use the remote-specific limits for both OpenHands
        # and the generated LiteLLM router config.
        OPENHANDS_LLM_TIMEOUT="${OPENHANDS_REMOTE_LLM_TIMEOUT:-7200}"
        export OPENHANDS_LLM_TIMEOUT
        MODEL_QUEUE_BACKEND_ALIAS=""
        MODEL_QUEUE_BACKEND_QUANT=""
        OPENHANDS_MODEL_QUEUE_SINGLE_MODEL=true
        OPENHANDS_REMOTE_MODEL_BACKEND=true
    elif [[ "$backend" == "basalt" || "$backend" == "strata" ]]; then
        single_model_args+=(--only-model "$model")
        webui_model_args+=(--single-model)
        MODEL_QUEUE_BACKEND_ALIAS="$model"
        MODEL_QUEUE_BACKEND_QUANT="$quant"
        OPENHANDS_MODEL_QUEUE_SINGLE_MODEL=true
        OPENHANDS_REMOTE_MODEL_BACKEND=false
    else
        MODEL_QUEUE_BACKEND_ALIAS=""
        MODEL_QUEUE_BACKEND_QUANT=""
        OPENHANDS_MODEL_QUEUE_SINGLE_MODEL=false
        OPENHANDS_REMOTE_MODEL_BACKEND=false
    fi
    export MODEL_QUEUE_BACKEND_ALIAS MODEL_QUEUE_BACKEND_QUANT OPENHANDS_MODEL_QUEUE_SINGLE_MODEL OPENHANDS_REMOTE_MODEL_BACKEND
    local model_server_url="http://llama-server:8080"
    MODEL_QUEUE_UPSTREAM_MODEL=""
    export MODEL_QUEUE_UPSTREAM_MODEL
    if [[ "$backend" != "openrouter" ]]; then
        python3 "$ROOT/scripts/models/prepare-llama-router.py" \
            --model "$model" --quant "$quant" --context "$context" \
            --kv-cache-type "${LLAMA_KV_CACHE_TYPE:-q8_0}" \
            --fit-target-mib "${LLAMA_FIT_TARGET_MIB:-1024}" \
            --model-root /models --output "$ROOT/runtime/llama-router.ini"
    fi
    local openrouter_litellm_args=() openrouter_webui_args=()
    if [[ "$backend" == "openrouter" ]]; then
        openrouter_litellm_args=(--openrouter-catalog "$openrouter_catalog" --openrouter-default-model "$openrouter_default_model")
        openrouter_webui_args=(--openrouter-catalog "$openrouter_catalog")
    fi
    python3 "$ROOT/scripts/models/prepare-litellm-router.py" \
        --context "$context" "${single_model_args[@]}" "${openrouter_litellm_args[@]}" --output "$ROOT/runtime/litellm-router.yaml"
    python3 "$ROOT/scripts/models/prepare-openwebui-router.py" \
        --context "$context" --default-model "$model" --default-quant "$quant" \
        "${webui_model_args[@]}" "${openrouter_webui_args[@]}" --output "$ROOT/runtime/openwebui-router.yaml" \
        --selector-output "$ROOT/runtime/openwebui-contexts.json"

    if [[ "$backend" == "metal" ]]; then
        stop_container_model_servers
        stop_local_model
        if curl --silent --fail --max-time 2 http://127.0.0.1:8080/health >/dev/null; then
            echo "A model server is already responding on port 8080; stop it before starting this stack." >&2
            exit 1
        fi
        LLAMA_API_BASE="http://host.docker.internal:8080/v1"
        model_server_url="http://host.docker.internal:8080"
        export LLAMA_API_BASE
        python3 "$ROOT/scripts/models/prepare-llama-router.py" \
            --model "$model" --quant "$quant" --context "$context" \
            --kv-cache-type "${LLAMA_KV_CACHE_TYPE:-q8_0}" \
            --fit-target-mib "${LLAMA_FIT_TARGET_MIB:-1024}" \
            --model-root "$ROOT/models" --output "$ROOT/runtime/llama-router-host.ini"
        "$ROOT/scripts/models/serve-model-router.sh" >"$RUNTIME_DIR/llama-server.log" 2>&1 &
        echo "$!" > "$PID_FILE"

        local ready=0 attempt
        for attempt in $(seq 1 90); do
            if curl --silent --fail --max-time 2 http://127.0.0.1:8080/health >/dev/null; then
                ready=1
                break
            fi
            if ! kill -0 "$(<"$PID_FILE")" 2>/dev/null; then
                echo "llama-server exited during startup. Log: $RUNTIME_DIR/llama-server.log" >&2
                tail -n 40 "$RUNTIME_DIR/llama-server.log" >&2
                rm -f "$PID_FILE"
                exit 1
            fi
            sleep 1
        done
        if [[ "$ready" != "1" ]]; then
            stop_local_model
            echo "Timed out waiting for llama-server. Log: $RUNTIME_DIR/llama-server.log" >&2
            exit 1
        fi
    elif [[ "$backend" == "basalt" || "$backend" == "strata" ]]; then
        stop_local_model
        stop_container_model_servers
        if [[ "$backend" == "basalt" ]]; then
            quant="${quant:-${DEFAULT_QUANT:-Q4_K_M}}"
            docker compose --env-file "$ROOT/.env" --profile basalt build basalt-server
            bash "$ROOT/scripts/models/prepare-basalt-model.sh" "$model" "$quant"
            if [[ "$model" == "qwen4-35b-a3b-heretic" ]]; then
                pack_name="Qwen4-35B-A3B-heretic-IQ4_XS"
            else
                pack_name="Qwen3.8-Flash-Next-IQ3_XXS"
            fi
            python3 "$ROOT/scripts/models/prepare-basalt-config.py" \
                --model "$model" --quant "$quant" --context "$context" \
                --model-path "/models/$model/$pack_name.basalt" \
                --output "$ROOT/runtime/basalt/basalt_config.json"
            model_server_url="http://basalt-server:8080"
            MODEL_QUEUE_UPSTREAM_MODEL="$model"
        else
            model_server_url="http://strata-server:8080"
            if [[ "$model" == "qwen4-35b-a3b-heretic" ]]; then
                MODEL_QUEUE_UPSTREAM_MODEL="qwen3.8-flash-next-custom-qwen4-35b-a3b-heretic"
            else
                MODEL_QUEUE_UPSTREAM_MODEL="iq3_xxs"
            fi
        fi
        LLAMA_API_BASE="$model_server_url/v1"
        export LLAMA_API_BASE MODEL_QUEUE_UPSTREAM_MODEL
    elif [[ "$backend" == "openrouter" ]]; then
        stop_local_model
        stop_container_model_servers
        LLAMA_API_BASE="https://openrouter.ai/api/v1"
        model_server_url="$LLAMA_API_BASE"
        export LLAMA_API_BASE
    else
        stop_local_model
        stop_container_model_servers
        LLAMA_API_BASE="http://llama-server:8080/v1"
        model_server_url="http://llama-server:8080"
        export LLAMA_API_BASE
    fi
    OPENHANDS_MODEL_SERVER_URL="$model_server_url"
    export OPENHANDS_MODEL_SERVER_URL
    # Asset previews use the local Strata vision endpoint by default. Never
    # route imported asset images through a remote model merely because the
    # selected chat backend is OpenRouter.
    if [[ -z "${GAME_ASSET_VLM_URL:-}" && "$backend" == "strata" \
          && "${STRATA_VISION:-cpu}" != "off" ]]; then
        GAME_ASSET_VLM_URL="$model_server_url/v1"
        GAME_ASSET_VLM_MODEL="${LOCAL_MODEL_ALIAS:-$model}"
    fi
    export GAME_ASSET_VLM_URL GAME_ASSET_VLM_MODEL

    local profiles=()
    local services=(litellm litellm-db model-portal open-webui ingress openhands-model-queue)
    local stack_startup_timeout="${STACK_STARTUP_TIMEOUT:-2400}"
    if [[ ! "$stack_startup_timeout" =~ ^[1-9][0-9]*$ ]]; then
        echo "STACK_STARTUP_TIMEOUT must be a positive number of seconds." >&2
        exit 2
    fi
    [[ "$backend" == "cuda" ]] && profiles+=(--profile cuda)
    [[ "$backend" == "basalt" ]] && profiles+=(--profile basalt)
    [[ "$backend" == "strata" ]] && profiles+=(--profile strata)
    if [[ "$agent" == "openhands" ]]; then
        profiles+=(--profile openhands)
        services+=(openhands-llm-gateway openhands game-assets-mcp unreal-mcp-bridge)
        bash "$ROOT/scripts/openhands/prepare-openhands-workspace.sh"
        bash "$ROOT/scripts/openhands/setup-blender.sh"
    fi
    [[ "$backend" == "cuda" ]] && services+=(llama-server)
    [[ "$backend" == "basalt" ]] && services+=(basalt-server)
    [[ "$backend" == "strata" ]] && services+=(strata-server strata-tokenizer-proxy)
    if [[ "$web_search" == "1" ]]; then
        profiles+=(--profile web-search)
        services+=(searxng web-search-mcp web-loader)
        export ENABLE_WEB_SEARCH=true
    else
        export ENABLE_WEB_SEARCH=false
        docker compose --env-file "$ROOT/.env" --profile web-search \
            stop searxng web-search-mcp web-loader
    fi

    if [[ "$agent" == "opencode" ]]; then
        local running
        running="$(docker compose --env-file "$ROOT/.env" --profile openhands ps --status running --services)"
        if printf '%s\n' "$running" | grep -qx openhands; then
            docker compose --env-file "$ROOT/.env" --profile openhands stop openhands
        fi
    fi

    docker compose --env-file "$ROOT/.env" build ingress model-portal memory-mcp file-edit-mcp
    if [[ "$agent" == "openhands" ]]; then
        docker compose --env-file "$ROOT/.env" --profile openhands build openhands repo-context-mcp unity-mcp game-assets-mcp unreal-mcp-bridge
    fi
    if ! docker compose --env-file "$ROOT/.env" "${profiles[@]}" up -d --wait \
        --wait-timeout "$stack_startup_timeout" "${services[@]}"; then
        stop_local_model
        exit 1
    fi
    # LiteLLM reads its generated model catalog only at startup.
    docker compose --env-file "$ROOT/.env" restart litellm
    if [[ "$agent" == "openhands" ]]; then
        bash "$ROOT/scripts/openhands/configure-openhands-defaults.sh"
    fi
    bash "$ROOT/scripts/backend/configure-openwebui-defaults.sh" "$web_search"
    printf '%s\n' "$agent" > "$MODE_FILE"
    echo "Stack ready. Model: $model${quant:+ ($quant)}; agent mode: $agent."
    echo "Model deadlines: request ${OPENHANDS_LLM_TIMEOUT:-500}s, queue wait ${MODEL_QUEUE_WAIT_TIMEOUT_MS:-60000}ms, request body ${MODEL_QUEUE_BODY_TIMEOUT_MS:-30000}ms, stream idle ${MODEL_QUEUE_STREAM_IDLE_TIMEOUT_MS:-90000}ms."
    echo "Open WebUI: http://localhost:${OPEN_WEBUI_PORT:-3000}"
    echo "Open WebUI signs in automatically as admin@localhost; the admin password is in the private .env."
    echo "Model accounts: ${BACKEND_PUBLIC_URL:-http://localhost:${LITELLM_PORT:-4000}}/register"
    if [[ "$agent" == "openhands" ]]; then
        echo "OpenHands sandbox: $sandbox_level"
        echo "OpenHands:   http://localhost:${OPENHANDS_PORT:-8000}/canvas"
        echo "Memory, repository evidence, file-editing, Unity/Unreal tooling, the shared game asset vault, Blender, 3MF, and search MCPs are provisioned automatically."
        echo "The Canvas model picker applies model, context, and reasoning settings to new conversations."
        if [[ "$OPENHANDS_HOST_TERMINAL_ENABLED" == "true" ]]; then
            echo "New conversations can switch between Docker and My PC (WSL) from the Canvas execution selector."
        fi
    else
        echo "OpenCode runs on the host and is not constrained by OpenHands sandbox settings."
        echo "OpenCode CLI: run scripts/code.sh from your project directory."
    fi
}

status() {
    ensure_env
    docker compose --env-file "$ROOT/.env" --profile cuda --profile openhands --profile web-search ps
    if [[ -f "$MODE_FILE" ]]; then
        printf 'Selected agent mode: %s\n' "$(<"$MODE_FILE")"
    fi
}

down() {
    check_agent_lock
    ensure_env
    docker compose --env-file "$ROOT/.env" --profile cuda --profile openhands --profile web-search --profile mcp-install down
    stop_local_model
    bash "$ROOT/scripts/openhands/openhands-host-terminal.sh" "${OPENHANDS_WORKSPACE_PATH:-$ROOT}" stop
    stop_unreal_mcp_bridge
    rm -f "$MODE_FILE"
}

command="${1:-}"
[[ -n "$command" ]] || { usage >&2; exit 2; }
shift

case "$command" in
    preload)
        [[ $# -eq 0 ]] || { usage >&2; exit 2; }
        preload
        ;;
    up)
        up "$@"
        ;;
    status)
        status
        ;;
    down)
        down
        ;;
    -h|--help)
        usage
        ;;
    *)
        echo "Unknown command: $command" >&2
        usage >&2
        exit 2
        ;;
esac
