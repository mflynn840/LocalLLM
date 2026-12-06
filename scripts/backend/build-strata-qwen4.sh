#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SOURCE="$ROOT/runtime/strata-qwen4-source"
COMMIT=584608c9dd25140a288833c282773d3f9b8f169c
mkdir -p "$ROOT/runtime"
if [[ ! -d "$SOURCE/.git" ]]; then
    git clone https://github.com/Niko1221/Strata.git "$SOURCE"
fi
git -C "$SOURCE" fetch --depth 1 origin refs/pull/7790/head:refs/remotes/origin/qwen4-35b-a3b-support
[[ "$(git -C "$SOURCE" rev-parse refs/remotes/origin/qwen4-35b-a3b-support)" == "$COMMIT" ]] || {
    echo "Strata Qwen4 source changed; review PR #7790 before updating the pinned build." >&2
    exit 1
}
git -C "$SOURCE" checkout --detach "$COMMIT"
python3 "$ROOT/scripts/backend/prepare-strata-qwen4.py" "$SOURCE"
python3 "$SOURCE/terminal/tools/make_profile.py" --no-base --n-layer 40 --n-expert 256 --out "$SOURCE/terminal/data/expert-profile.bin"
docker build -f "$SOURCE/tools/docker/Dockerfile.src" -t local-ai-strata:qwen4-heretic-base \
    --build-arg CUDA_ARCHITECTURES=120 --build-arg BUILD_HY4=0 "$SOURCE"
cat > "$SOURCE/Dockerfile.qwen4-overlay" <<'DOCKER'
FROM local-ai-strata:qwen4-heretic-base
COPY terminal/setup.py /opt/strata/terminal/setup.py
COPY terminal/strata_control/models.py /opt/strata/terminal/strata_control/models.py
COPY terminal/data/gguf_fingerprints.json /opt/strata/terminal/data/gguf_fingerprints.json
COPY terminal/data/expert-profile.bin /opt/strata/terminal/data/expert-profile.bin
COPY tools/docker/entrypoint.sh /opt/strata/entrypoint.sh
DOCKER
docker build -f "$SOURCE/Dockerfile.qwen4-overlay" -t local-ai-strata:qwen4-heretic "$SOURCE"
docker build -f "$ROOT/scripts/backend/Dockerfile.strata-qwen4-vision" \
    -t local-ai-strata:qwen4-heretic-vision "$ROOT"
