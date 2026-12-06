# Project image starter. Keep Isaac Lab/Sim, CUDA and RL-library versions aligned.
FROM nvcr.io/nvidia/isaac-lab:3.0.0@sha256:f70acc9ed3bc3fc67099a0c5715379c432cc9965623cabbaf54f74599997e245

WORKDIR /workspace
ENV PATH="/opt/isaaclab-venv/bin:${PATH}"
COPY . .
RUN python -m compileall -q src
CMD ["bash"]
