FROM python:3.12-slim

ENV HOME=/home/memory \
    HF_HOME=/data/huggingface \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/mcp-memory-service/.venv

WORKDIR /opt/mcp-memory-service

RUN python -m pip install --no-cache-dir uv==0.12.2

COPY upstream/ ./

RUN uv sync --locked --no-dev && \
    mkdir -p /data /home/memory && \
    chown -R 10001:10001 /data /home/memory /opt/mcp-memory-service

ENV PATH=/opt/mcp-memory-service/.venv/bin:$PATH

USER 10001:10001

CMD ["memory", "server", "--streamable-http", "--sse-host", "0.0.0.0", "--sse-port", "8000"]
