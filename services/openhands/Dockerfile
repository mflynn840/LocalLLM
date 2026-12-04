FROM ghcr.io/openhands/agent-canvas:1.43.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ripgrep && rm -r /var/lib/apt/lists/*
RUN mkdir -p /home/openhands/.cache && chown openhands:openhands /home/openhands/.cache
RUN mkdir -p /tmp/conversation-worktrees && chown openhands:openhands /tmp/conversation-worktrees
COPY static-server.mjs /opt/agent-canvas/static-server.mjs
COPY execution-mode.mjs /opt/agent-canvas/execution-mode.mjs
COPY model-manager.mjs /opt/agent-canvas/model-manager.mjs
COPY host-terminal.py /opt/agent-canvas/host-terminal.py
COPY ssh-mcp.py /opt/agent-canvas/ssh-mcp.py
COPY openhands_capabilities.py /opt/agent-canvas/openhands_capabilities.py
COPY playwright-mcp.json /opt/agent-canvas/playwright-mcp.json
COPY install-execution-mode.py /tmp/install-execution-mode.py
COPY launch_patches.py /tmp/launch_patches.py
COPY local_execution.py /tmp/local_execution.py
COPY skill_selection.py /tmp/skill_selection.py
COPY frontend/ /tmp/frontend/
RUN python /tmp/install-execution-mode.py && \
    printf '%s\n' '#!/bin/sh' 'exec python /opt/agent-canvas/host-terminal.py client "$@"' > /usr/local/bin/openhands-host-terminal && \
    printf '%s\n' '#!/bin/sh' 'exec python /opt/agent-canvas/openhands_capabilities.py "$@"' > /usr/local/bin/openhands-cap && \
    chmod 0755 /usr/local/bin/openhands-host-terminal /usr/local/bin/openhands-cap /opt/agent-canvas/host-terminal.py && \
    rm -r /tmp/install-execution-mode.py /tmp/launch_patches.py /tmp/local_execution.py /tmp/skill_selection.py /tmp/frontend
