ARG YOLO_BASE_IMAGE
FROM ${YOLO_BASE_IMAGE}

ARG HAILO_DFC_WHEEL
ARG HAILO_DFC_SHA256
ARG HAILORT_WHEEL
ARG HAILORT_WHEEL_SHA256
ARG HAILORT_DEB
ARG HAILORT_DEB_SHA256

LABEL org.engbench.hailo-dfc-sha256=${HAILO_DFC_SHA256} \
      org.engbench.hailort-wheel-sha256=${HAILORT_WHEEL_SHA256} \
      org.engbench.hailort-deb-sha256=${HAILORT_DEB_SHA256}

WORKDIR /workspace

COPY wheels/ /opt/hailo-wheels/

RUN ln -sfn /opt/isaaclab-venv/bin/python3 /usr/local/bin/python \
    && test -n "${HAILO_DFC_WHEEL}" \
    && test -n "${HAILORT_WHEEL}" \
    && test -n "${HAILORT_DEB}" \
    && test -f "/opt/hailo-wheels/${HAILO_DFC_WHEEL}" \
    && test -f "/opt/hailo-wheels/${HAILORT_WHEEL}" \
    && test -f "/opt/hailo-wheels/${HAILORT_DEB}" \
    && echo "${HAILO_DFC_SHA256}  /opt/hailo-wheels/${HAILO_DFC_WHEEL}" | sha256sum -c - \
    && echo "${HAILORT_WHEEL_SHA256}  /opt/hailo-wheels/${HAILORT_WHEEL}" | sha256sum -c - \
    && echo "${HAILORT_DEB_SHA256}  /opt/hailo-wheels/${HAILORT_DEB}" | sha256sum -c - \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential=12.10ubuntu1 \
        cmake=3.28.3-1build7 \
        libopencv-dev=4.6.0+dfsg-13.1ubuntu1 \
        "/opt/hailo-wheels/${HAILORT_DEB}" \
    && python -m pip install --no-cache-dir "/opt/hailo-wheels/${HAILORT_WHEEL}" "/opt/hailo-wheels/${HAILO_DFC_WHEEL}" \
    && rm -rf /var/lib/apt/lists/* /opt/hailo-wheels

CMD ["python", "--version"]
