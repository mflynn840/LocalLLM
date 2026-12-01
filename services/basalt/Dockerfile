ARG CUDA_VERSION=13.4.3
FROM nvidia/cuda:${CUDA_VERSION}-runtime-ubuntu24.04

ARG BASALT_VERSION=0.6.0
ENV DEBIAN_FRONTEND=noninteractive \
    HOME=/data \
    PATH=/opt/basalt/bin:/opt/basalt/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/basalt \
    && curl -fsSL "https://github.com/jesdga95/basalt/releases/download/v${BASALT_VERSION}/basalt-v${BASALT_VERSION}-linux-x64.tar.gz" \
       | tar -xz --strip-components=1 -C /opt/basalt \
    && python3 -m venv /opt/basalt/.venv \
    && /opt/basalt/.venv/bin/pip install --no-cache-dir -r /opt/basalt/requirements.txt \
    && apt-get purge -y --auto-remove curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/basalt
EXPOSE 8080
ENTRYPOINT ["basalt", "serve", "--config", "/data/basalt_config.json", "--host", "0.0.0.0"]
