ARG CUDA_VERSION=13.4.3
FROM nvidia/cuda:${CUDA_VERSION}-devel-ubuntu24.04 AS builder

ARG BASALT_COMMIT=8d6b69576edf84c6f61ec7c09ed5f3fb5eb0bacc
ARG BUILD_JOBS=8
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates cmake curl python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/basalt \
    && curl -fsSL "https://github.com/jesdga95/basalt/archive/${BASALT_COMMIT}.tar.gz" \
       | tar -xz --strip-components=1 -C /opt/basalt

WORKDIR /opt/basalt
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBASALT_MODELS=qwen4exp \
    && cmake --build build -j"${BUILD_JOBS}" \
    && python3 -m venv .venv \
    && .venv/bin/pip install --no-cache-dir -r requirements.txt

FROM nvidia/cuda:${CUDA_VERSION}-runtime-ubuntu24.04
ENV DEBIAN_FRONTEND=noninteractive \
    HOME=/data \
    PATH=/opt/basalt/bin:/opt/basalt/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates python3 \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/basalt

WORKDIR /opt/basalt
COPY --from=builder /opt/basalt/.venv /opt/basalt/.venv
COPY --from=builder /opt/basalt/bin /opt/basalt/bin
COPY --from=builder /opt/basalt/serve /opt/basalt/serve
COPY --from=builder /opt/basalt/tools /opt/basalt/tools
COPY --from=builder /opt/basalt/data /opt/basalt/data
COPY --from=builder /opt/basalt/requirements.txt /opt/basalt/requirements.txt
COPY --from=builder /opt/basalt/LICENSE /opt/basalt/THIRD_PARTY_LICENSES /opt/basalt/

EXPOSE 8080
ENTRYPOINT ["basalt", "serve", "--config", "/data/basalt_config.json", "--host", "0.0.0.0"]
