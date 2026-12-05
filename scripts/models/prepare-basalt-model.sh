#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MODEL_ALIAS="${1:?model alias required}"
QUANT="${2:?quantization required}"

if [[ "$MODEL_ALIAS" == qwen4-35b-a3b-heretic && "$QUANT" == IQ4_XS ]]; then
    pack_name="Qwen4-35B-A3B-heretic-IQ4_XS"
    convert_args=(--mmproj "/models/$MODEL_ALIAS/mmproj-Qwen4-35B-A3B-heretic-BF16.gguf" --compat-bf16)
elif [[ "$MODEL_ALIAS" == qwen3.8-flash-next && "$QUANT" == IQ3_XXS ]]; then
    pack_name="Qwen3.8-Flash-Next-IQ3_XXS"
    convert_args=(--mtp-source /convert/convert/mtp --mtp-dense /convert/convert/mtp/rt/dense.bin --draft-vocab /convert/convert/mtp/rt/draft_vocab.bin --no-vision --compat-bf16 --name "$pack_name")
else
    echo "Basalt in this stack supports qwen4-35b-a3b-heretic:IQ4_XS and qwen3.8-flash-next:IQ3_XXS." >&2
    exit 2
fi
image="local-ai-basalt:qwen4"
source_path="$("$ROOT/scripts/models.sh" resolve "$MODEL_ALIAS" "$QUANT")"
output="$ROOT/models/$MODEL_ALIAS/$pack_name.basalt"
if [[ ! -s "$output" ]]; then
    echo "Converting the GGUF shards into a Basalt pack. This needs free space for an additional model-sized file."
    docker run --rm \
        --entrypoint /opt/basalt/.venv/bin/python \
        -v "$ROOT/models:/models" \
        -v "$ROOT/runtime/basalt-convert:/convert:ro" \
        "$image" \
        /opt/basalt/tools/convert/convert.py \
        --gguf "/models/$source_path" \
        --out "/models/$MODEL_ALIAS/$pack_name.basalt" \
        "${convert_args[@]}"
fi
[[ -s "$output" ]] || { echo "Basalt conversion did not produce $output" >&2; exit 1; }
