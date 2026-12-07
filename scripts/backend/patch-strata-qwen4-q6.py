#!/usr/bin/env python3
"""Register the pinned Qwen4 Heretic Q6_K GGUF with the existing Strata engine."""

import json
import sys
from pathlib import Path


Q6_TENSOR_BYTES = 0  # Replaced after validating the downloaded GGUF tensor table.
Q6_FILE = "Qwen4-35B-A3B-heretic-Q6_K.gguf"
Q6_REPO = "aimeri/Qwen4-35B-A3B-heretic-GGUF"


root = Path(sys.argv[1]).resolve()
models_py = root / "strata_control/models.py"
source = models_py.read_text()
if '"qwen/Q6_K"' not in source:
    anchor = '"qwen/Q4_K_M",'
    if source.count(anchor) != 1:
        raise SystemExit("Could not locate the custom Qwen4 quantization allowlist in Strata")
    models_py.write_text(source.replace(anchor, anchor + ' "qwen/Q6_K",', 1))

setup_py = root / "setup.py"
source = setup_py.read_text()
q6_entry = (
    '    "Q6_K": {"about": "6-bit K-quant Qwen4 Heretic model", '
    '"download_gb": 51.1, "ram_gb": 48, "arena_gb": 30.0, '
    '"families": ("qwen",), "pack_args": ["--compat-bf16"]},\n'
)
if q6_entry not in source:
    anchor = '    "IQ3_S": {"about":'
    if source.count(anchor) != 1:
        raise SystemExit("Could not locate the Strata Qwen4 quantization setup table")
    setup_py.write_text(source.replace(anchor, q6_entry + anchor, 1))

if Q6_TENSOR_BYTES <= 0:
    raise SystemExit("The Q6 GGUF tensor byte count has not been verified")
fingerprints_path = root / "data/gguf_fingerprints.json"
fingerprints = json.loads(fingerprints_path.read_text())
fingerprints["qwen/Q6_K"] = {
    "arch": "qwen4exp",
    "tensors": 882,
    "bytes": Q6_TENSOR_BYTES,
    "expert_bytes": {"Q6_K": 1},
    "files": [Q6_FILE],
    "repo": Q6_REPO,
}
fingerprints_path.write_text(json.dumps(fingerprints, indent=1) + "\n")
