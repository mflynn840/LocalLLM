# syntax=docker/dockerfile:1.7
FROM nvcr.io/nvidia/isaac-lab:3.0.0@sha256:f70acc9ed3bc3fc67099a0c5715379c432cc9965623cabbaf54f74599997e245

ARG HAILO_DFC_WHEEL=hailo_dataflow_compiler-3.34.0-py3-none-linux_x86_64.whl
ARG HAILO_DFC_SHA256=f539ebb5997149ec68ca443a547196a03d28c624fbb072fdcd22a7d37fad9fb1
WORKDIR /workspace
USER root
ENV PATH="/opt/isaaclab-venv/bin:${PATH}"
RUN chown isaaclab:isaaclab /workspace
RUN test "$(uname -m)" = x86_64 \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential=12.10ubuntu1 \
        cmake=3.28.3-1build7 \
        libopencv-dev=4.6.0+dfsg-13.1ubuntu1 \
        lsb-release=12.0-2 \
        python3-tk=3.12.3-0ubuntu1 \
        python3.12-dev=3.12.3-1ubuntu0.18 \
        graphviz=2.42.2-9ubuntu0.1 \
        libgraphviz-dev=2.42.2-9ubuntu0.1 \
        bsdextrautils=2.39.3-9ubuntu6.7 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=hailo_vendor ${HAILO_DFC_WHEEL} /tmp/${HAILO_DFC_WHEEL}
RUN echo "${HAILO_DFC_SHA256}  /tmp/${HAILO_DFC_WHEEL}" | sha256sum -c - \
    && python3 -m venv /opt/hailo-dfc \
    && /opt/hailo-dfc/bin/python -m pip install --no-cache-dir "/tmp/${HAILO_DFC_WHEEL}" \
    && /opt/hailo-dfc/bin/python -c 'import hailo_sdk_client' \
    && python3 -c 'import torch; print(torch.__version__)' \
    && rm -rf /var/lib/apt/lists/* \
    && rm "/tmp/${HAILO_DFC_WHEEL}"
ENV HAILO_DFC_PYTHON=/opt/hailo-dfc/bin/python
ENV UV_PROJECT_ENVIRONMENT=/workspace/.venv
# This workbench does not launch Omniverse Kit, so disable the base image's
# inherited Isaac Sim healthcheck.
HEALTHCHECK NONE
USER isaaclab
COPY --chown=isaaclab:isaaclab pyproject.toml uv.lock ./
RUN unset VIRTUAL_ENV && uv sync --locked --group dev --no-install-project
COPY --chown=isaaclab:isaaclab . .
RUN python3 -m compileall -q src
CMD ["bash"]
