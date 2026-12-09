FROM node:22-bookworm-slim AS context7-builder
WORKDIR /context7
COPY third_party/context7-build/package.json ./package.json
COPY third_party/context7-build/pnpm-workspace.yaml ./pnpm-workspace.yaml
COPY third_party/context7-build/pnpm-lock.yaml ./pnpm-lock.yaml
COPY third_party/context7-build/tsconfig.json ./tsconfig.json
COPY third_party/context7-mcp/ ./packages/mcp/
RUN npm install --global pnpm@10.34.9 && \
    pnpm install --filter @upstash/context7-mcp --frozen-lockfile && \
    pnpm --filter @upstash/context7-mcp run build && \
    pnpm --filter @upstash/context7-mcp exec esbuild dist/index.js --bundle --platform=node --target=node20 --format=esm --outfile=mcpb/stage/server/dist/index.mjs --banner:js="import { createRequire } from 'node:module'; const require = createRequire(import.meta.url);"

FROM node:24-bookworm-slim AS filesystem-builder
WORKDIR /filesystem
COPY third_party/filesystem-mcp/tsconfig.json ./tsconfig.json
COPY third_party/filesystem-mcp/upstream/ ./src/filesystem/
RUN cd /filesystem/src/filesystem && \
    npm ci --no-audit --no-fund && \
    npm run build && \
    npm prune --omit=dev --no-audit --no-fund

FROM node:24-bookworm-slim AS sequential-thinking-builder
WORKDIR /sequential-thinking
COPY third_party/sequential-thinking/tsconfig.json ./tsconfig.json
COPY third_party/sequential-thinking/upstream/ ./src/sequentialthinking/
RUN cd /sequential-thinking/src/sequentialthinking && \
    npm ci --ignore-scripts --no-audit --no-fund && \
    npm run build && \
    npm prune --omit=dev --ignore-scripts --no-audit --no-fund

FROM node:22-bookworm-slim AS playwright-mcp-builder
WORKDIR /playwright-mcp
COPY third_party/playwright-mcp/upstream/package.json ./package.json
COPY third_party/playwright-mcp/upstream/package-lock.json ./package-lock.json
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund
COPY third_party/playwright-mcp/upstream/cli.js ./cli.js
COPY third_party/playwright-mcp/upstream/index.js ./index.js

FROM golang:1.25.14-bookworm AS lazy-tool-builder
WORKDIR /src
COPY third_party/lazy-tool/ ./
RUN mkdir -p /out && \
    CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/lazy-tool ./cmd/lazy-tool

FROM ghcr.io/openhands/agent-canvas:1.43.0@sha256:bcdbb3fb9610f14eda67f39fc609f162ad8c3c28697d6ff3f4adae55c15c3f1d
USER root
ARG OPENHANDS_UID=1000
ENV NO_COLOR=1 FORCE_COLOR=0 PAGER=cat GIT_PAGER=cat TERM=dumb COLUMNS=120 LINES=40 CLICOLOR=0 CLICOLOR_FORCE=0 LS_COLORS=
RUN usermod --non-unique --uid "${OPENHANDS_UID}" openhands && \
    chown -R openhands:openhands /home/openhands
RUN apt-get update && apt-get install -y --no-install-recommends ripgrep libegl1 libgl1 xvfb xauth && rm -r /var/lib/apt/lists/*
RUN mkdir -p /home/openhands/.cache && chown openhands:openhands /home/openhands/.cache
RUN mkdir -p /tmp/conversation-worktrees && chown openhands:openhands /tmp/conversation-worktrees
COPY static-server.mjs /opt/agent-canvas/static-server.mjs
COPY bind-host.mjs /opt/agent-canvas/bind-host.mjs
COPY proxy-utils.mjs /opt/agent-canvas/proxy-utils.mjs
COPY mars-web-bridge.mjs /opt/agent-canvas/mars-web-bridge.mjs
COPY execution-mode.mjs /opt/agent-canvas/execution-mode.mjs
COPY model-manager.mjs /opt/agent-canvas/model-manager.mjs
COPY local-model-context.mjs /opt/agent-canvas/local-model-context.mjs
COPY host-terminal.py /opt/agent-canvas/host-terminal.py
COPY ssh-mcp.py /opt/agent-canvas/ssh-mcp.py
COPY unity_mcp_resources.py /opt/agent-canvas/unity_mcp_resources.py
COPY cad_mcp_common.py /opt/agent-canvas/cad_mcp_common.py
COPY blender_mcp.py /opt/agent-canvas/blender_mcp.py
COPY blender_mcp_upstream_tools.py /opt/agent-canvas/blender_mcp_upstream_tools.py
COPY three_mf_mcp.py /opt/agent-canvas/three_mf_mcp.py
COPY orcaslicer_mcp/ /opt/agent-canvas/orcaslicer_mcp/
COPY orcaslicer_mcp_launcher.py /opt/agent-canvas/orcaslicer_mcp_launcher.py
COPY THIRD_PARTY_NOTICES.md /usr/share/licenses/local-blender-mcp/THIRD_PARTY_NOTICES.md
COPY third_party/mcp-for-blender/LICENSE /usr/share/licenses/local-blender-mcp/GPL-3.0-or-later
COPY third_party/mlflow-mcp/upstream/ /opt/agent-canvas/third_party/mlflow-mcp/upstream/
COPY third_party/mlflow-mcp/upstream/LICENSE /usr/share/licenses/mlflow-mcp/MIT
COPY third_party/arxiv-mcp-server/upstream/ /opt/agent-canvas/third_party/arxiv-mcp-server/upstream/
COPY third_party/arxiv-mcp-server/upstream/LICENSE /usr/share/licenses/arxiv-mcp-server/Apache-2.0
COPY third_party/mcp-paperswithcode/upstream/ /opt/agent-canvas/third_party/mcp-paperswithcode/upstream/
COPY third_party/mcp-paperswithcode/upstream/LICENSE /usr/share/licenses/mcp-paperswithcode/MIT
COPY openhands_capabilities.py /opt/agent-canvas/openhands_capabilities.py
COPY playwright-mcp.json /opt/agent-canvas/playwright-mcp.json
COPY --from=context7-builder /context7/packages/mcp/mcpb/stage/ /opt/agent-canvas/context7-mcp/
COPY --from=context7-builder /context7/packages/mcp/package.json /opt/agent-canvas/context7-mcp/package.json
COPY --from=filesystem-builder /filesystem/src/filesystem/dist/ /opt/agent-canvas/filesystem-mcp/dist/
COPY --from=filesystem-builder /filesystem/src/filesystem/node_modules/ /opt/agent-canvas/filesystem-mcp/node_modules/
COPY --from=filesystem-builder /filesystem/src/filesystem/package.json /opt/agent-canvas/filesystem-mcp/package.json
COPY third_party/filesystem-mcp/upstream/LICENSE /usr/share/licenses/local-filesystem-mcp/LICENSE
COPY --from=sequential-thinking-builder /sequential-thinking/src/sequentialthinking/dist/ /opt/agent-canvas/sequential-thinking-mcp/dist/
COPY --from=sequential-thinking-builder /sequential-thinking/src/sequentialthinking/node_modules/ /opt/agent-canvas/sequential-thinking-mcp/node_modules/
COPY --from=sequential-thinking-builder /sequential-thinking/src/sequentialthinking/package.json /opt/agent-canvas/sequential-thinking-mcp/package.json
COPY third_party/sequential-thinking/upstream/LICENSE /usr/share/licenses/sequential-thinking-mcp/LICENSE
COPY third_party/context7-mcp/LICENSE /usr/share/licenses/context7-mcp/MIT
COPY --from=lazy-tool-builder /out/lazy-tool /usr/local/bin/lazy-tool
COPY lazy-tool.yaml /opt/agent-canvas/lazy-tool.yaml
COPY third_party/lazy-tool/LICENSE /usr/share/licenses/lazy-tool/MIT
COPY --from=playwright-mcp-builder /playwright-mcp/node_modules/ /opt/agent-canvas/playwright-mcp/node_modules/
COPY --from=playwright-mcp-builder /playwright-mcp/package.json /opt/agent-canvas/playwright-mcp/package.json
COPY --from=playwright-mcp-builder /playwright-mcp/cli.js /opt/agent-canvas/playwright-mcp/cli.js
COPY --from=playwright-mcp-builder /playwright-mcp/index.js /opt/agent-canvas/playwright-mcp/index.js
COPY third_party/playwright-mcp/upstream/LICENSE /usr/share/licenses/playwright-mcp/Apache-2.0
COPY install-execution-mode.py /tmp/install-execution-mode.py
COPY launch_patches.py /tmp/launch_patches.py
COPY fuzzy_stuck.py /tmp/fuzzy_stuck.py
COPY qwen_token_count.py /tmp/qwen_token_count.py
COPY local_execution.py /tmp/local_execution.py
COPY async_subagents.py /tmp/async_subagents.py
COPY prompt_budget.py /tmp/prompt_budget.py
COPY mcp_lifecycle.py /tmp/mcp_lifecycle.py
COPY terminal_tool_args.py /tmp/terminal_tool_args.py
COPY tool_call_args.py /tmp/tool_call_args.py
COPY skill_selection.py /tmp/skill_selection.py
COPY workspace_switch.py /tmp/workspace_switch.py
COPY frontend/ /tmp/frontend/
COPY requirements-canvas-extra.txt /tmp/requirements-canvas-extra.txt
RUN python -m pip install --no-cache-dir --no-deps -r /tmp/requirements-canvas-extra.txt
RUN python /tmp/install-execution-mode.py && \
    printf '%s\n' '#!/bin/sh' 'exec python /opt/agent-canvas/host-terminal.py client "$@"' > /usr/local/bin/openhands-host-terminal && \
    printf '%s\n' '#!/bin/sh' 'exec python /opt/agent-canvas/openhands_capabilities.py "$@"' > /usr/local/bin/openhands-cap && \
    chmod 0755 /usr/local/bin/openhands-host-terminal /usr/local/bin/openhands-cap /opt/agent-canvas/host-terminal.py && \
    rm -r /tmp/install-execution-mode.py /tmp/launch_patches.py /tmp/fuzzy_stuck.py /tmp/qwen_token_count.py /tmp/local_execution.py /tmp/async_subagents.py /tmp/prompt_budget.py /tmp/mcp_lifecycle.py /tmp/terminal_tool_args.py /tmp/tool_call_args.py /tmp/skill_selection.py /tmp/workspace_switch.py /tmp/frontend /tmp/requirements-canvas-extra.txt && \
    mkdir -p /home/openhands/.agents/skills/unity-mcp-orchestrator && \
    chown openhands:openhands /home/openhands/.agents/skills/unity-mcp-orchestrator
