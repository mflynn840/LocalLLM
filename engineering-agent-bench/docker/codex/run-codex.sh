#!/usr/bin/env bash
set -Eeuo pipefail

: "${LITELLM_API_KEY:?LITELLM_API_KEY is required}"
export HOME="${HOME:-/tmp/codex}"
export CODEX_HOME="${CODEX_HOME:-/tmp/codex}"
mkdir -p "$CODEX_HOME"
cat > "$CODEX_HOME/config.toml" <<'EOF'
model = "openai.gpt-5.6-terra"
model_provider = "litellm"
model_reasoning_effort = "xhigh"

[model_providers.litellm]
name = "litellm"
base_url = "https://litellm.csde.caci.com/"
env_key = "LITELLM_API_KEY"
wire_api = "responses"
EOF
CODEX_BINARY=/usr/local/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex
exec "$CODEX_BINARY" exec --ephemeral --skip-git-repo-check \
  --dangerously-bypass-approvals-and-sandbox --json --cd /workspace "$@"
