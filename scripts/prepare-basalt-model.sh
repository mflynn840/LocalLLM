#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL_ALIAS="${1:?model alias required}"
QUANT="${2:?quantization required}"

[[ "$MODEL_ALIAS" == qwen3.8-flash-next && "$QUANT" == IQ3_XXS ]] || {
    echo "Basalt is configured for qwen3.8-flash-next:IQ3_XXS." >&2
    exit 2
}
source_path="$("$ROOT/scripts/models.sh" resolve "$MODEL_ALIAS" "$QUANT")"
output="$ROOT/models/$MODEL_ALIAS/Qwen3.8-Flash-Next-IQ3_XXS.basalt"
mtp="$ROOT/runtime/basalt-convert/convert/mtp"
if [[ ! -s "$output" ]]; then
    [[ -d "$mtp/tensors" && -s "$mtp/rt/dense.bin" && -s "$mtp/rt/draft_vocab.bin" ]] || {
        echo "Basalt MTP conversion files are missing. Download the Basalt conversion kit first." >&2
        exit 1
    }
    echo "Converting the GGUF shards into a Basalt pack. This needs free space for an additional model-sized file."
    docker run --rm \
        --entrypoint /opt/basalt/.venv/bin/python \
        --workdir /source \
        -e PYTHONPATH=/source \
        -v "$ROOT/models:/models" \
        -v "$ROOT/runtime/basalt-convert:/convert:ro" \
        -v "$ROOT/runtime/basalt-convert/source:/source:ro" \
        local-ai-basalt:0.6.0 \
        /source/tools/convert/convert.py \
        --gguf "/models/$source_path" \
        --out "/models/$MODEL_ALIAS/Qwen3.8-Flash-Next-IQ3_XXS.basalt" \
        --mtp-source /convert/convert/mtp \
        --mtp-dense /convert/convert/mtp/rt/dense.bin \
        --draft-vocab /convert/convert/mtp/rt/draft_vocab.bin \
        --no-vision \
        --compat-bf16 \
        --name "Qwen3.8-Flash-Next-IQ3_XXS"
fi
[[ -s "$output" ]] || { echo "Basalt conversion did not produce $output" >&2; exit 1; }
