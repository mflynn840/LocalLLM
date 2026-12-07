#!/usr/bin/env python3
"""Apply the Qwen4/Q4_K_M/Q6_K compatibility overlay to pinned Strata."""
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()

def replace(path, old, new):
    file = root / path
    data = file.read_text()
    if old not in data and new in data:
        return
    if old not in data:
        raise SystemExit(f"Could not apply Strata Qwen4 patch to {path}")
    file.write_text(data.replace(old, new))

replace(
    "tools/docker/Dockerfile.src",
    "-DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_PORTABLE=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_BUILD_HY4_FLASH=ON \\",
    "-DSTRATA_GEOMETRY=q4_lite -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DCMAKE_INSTALL_RPATH='$ORIGIN' -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_PORTABLE=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_BUILD_HY4_FLASH=ON \\",
)
replace(
    "terminal/strata_control/models.py",
    '"qwen/IQ3_S",\n',
    '"qwen/IQ3_S", "qwen/Q4_K_M", "qwen/Q6_K",\n',
)
replace(
    "terminal/setup.py",
    '    "IQ3_S": {"about":',
    '    "Q4_K_M": {"about": "4-bit K-quant Qwen4 Heretic model", "download_gb": 36.0, "ram_gb": 24, "arena_gb": 22.0, "families": ("qwen",), "pack_args": ["--compat-bf16"]},\n    "Q6_K": {"about": "6-bit K-quant Qwen4 Heretic model", "download_gb": 51.1, "ram_gb": 48, "arena_gb": 30.0, "families": ("qwen",), "pack_args": ["--compat-bf16"]},\n    "IQ3_S": {"about":',
)
replace(
    "terminal/setup.py",
    '*fam.get("pack_args", [])], env=env)',
    '*MODELS.get(model, {}).get("pack_args", []), *fam.get("pack_args", [])], env=env)',
)
replace(
    "tools/docker/entrypoint.sh",
    '[ -n "${FAMILY:-}" ]      && { set -- "$@" --family "$FAMILY"; have=1; }\n',
    '[ -n "${FAMILY:-}" ]      && { set -- "$@" --family "$FAMILY"; have=1; }\n[ -n "${CUSTOM_LABEL:-}" ] && { set -- "$@" --custom-label "$CUSTOM_LABEL"; have=1; }\n',
)
fingerprints_path = root / "terminal/data/gguf_fingerprints.json"
fingerprints = json.loads(fingerprints_path.read_text())
fingerprints["qwen/Q4_K_M"] = {
    "arch": "qwen4exp",
    "tensors": 882,
    "bytes": 35996910080,
    "expert_bytes": {"Q4_K": 1, "Q6_K": 1},
    "files": ["Qwen4-35B-A3B-heretic-Q4_K_M.gguf"],
    "repo": "aimeri/Qwen4-35B-A3B-heretic-GGUF",
}
fingerprints_path.write_text(json.dumps(fingerprints, indent=1) + "\n")

# Preserve Strata's default profile in the cloned tree for provenance; generate a matching 40x256 profile.
