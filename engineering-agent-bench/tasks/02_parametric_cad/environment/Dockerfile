ARG CAD_BASE_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM ${CAD_BASE_IMAGE}

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openscad=2021.01-8 \
        xvfb=2:21.1.16-1.3+deb13u4 \
        xauth=1:1.1.2-1.1 \
        ca-certificates=20250419+deb13u1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
CMD ["/bin/sh"]
