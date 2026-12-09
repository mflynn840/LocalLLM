FROM node:20.20.0-bookworm-slim AS codex
RUN npm install --global @openai/codex@0.174.0 \
    && cd /usr/local/lib/node_modules/@openai/codex \
    && npm install --no-save --include=optional \
      "@openai/codex-linux-x64@npm:@openai/codex@0.174.0-linux-x64"

FROM local-ai-craig-cifar100:1.0
COPY --from=codex /usr/local/bin/node /usr/local/bin/node
COPY --from=codex /usr/local/bin/codex /usr/local/bin/codex
COPY --from=codex /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN apt-get update && apt-get install -y --no-install-recommends build-essential git ripgrep \
    && rm -rf /var/lib/apt/lists/*
COPY run-codex.sh /opt/bench/run-codex.sh
RUN chmod 0755 /opt/bench/run-codex.sh
ENTRYPOINT ["/opt/bench/run-codex.sh"]
