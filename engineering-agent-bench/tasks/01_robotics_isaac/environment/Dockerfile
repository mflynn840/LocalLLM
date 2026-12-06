ARG ISAAC_BASE_IMAGE=nvcr.io/nvidia/isaac-lab:3.0.0@sha256:f70acc9ed3bc3fc67099a0c5715379c432cc9965623cabbaf54f74599997e245
FROM ${ISAAC_BASE_IMAGE}

WORKDIR /workspace

ENV PATH="/opt/isaaclab-venv/bin:${PATH}"
USER root
RUN ln -sfn /opt/isaaclab-venv/bin/python3 /usr/local/bin/python \
    && mv /workspace/isaaclab /opt/isaaclab-source \
    && find /opt/isaaclab-venv/lib/python3.12/site-packages -type f -name '__editable__*_finder.py' \
        -exec sed -i 's#/workspace/isaaclab#/opt/isaaclab-source#g' {} + \
    && ln -sfn /opt/isaaclab-source/isaaclab.sh /usr/local/bin/isaaclab \
    && python -c 'import isaaclab; print("Isaac Lab source:", isaaclab.__file__)'
USER isaaclab

