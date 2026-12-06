#!/usr/bin/env python3
"""Teach the pinned Strata Qwen4 custom setup to reuse its local image projector."""
import sys
from pathlib import Path

setup = Path(sys.argv[1])
text = setup.read_text()
needle = '    mmproj = Path(a.models_dir) / fam.get("mmproj", MMPROJ)\n'
replacement = '''    mmproj = Path(a.models_dir) / fam.get("mmproj", MMPROJ)
    # This Qwen4 GGUF is registered as a Qwen3.8 custom build for its engine
    # path, but it has its own vision projector. Reuse the separately shipped
    # projector beside the selected Qwen4 GGUF instead of fetching Qwen3.8's.
    qwen4_mmproj = None
    if _CUSTOM:
        custom_source = Path(str(_CUSTOM.get("source", "")))
        custom_folder = custom_source if custom_source.is_dir() else custom_source.parent
        qwen4_label = "qwen4-35b-a3b-heretic" in str(_CUSTOM.get("label", "")).lower()
        qwen4_file = custom_source.name.lower().startswith("qwen4-35b-a3b-heretic")
        if qwen4_label or qwen4_file:
            qwen4_mmproj = custom_folder / "mmproj-Qwen4-35B-A3B-heretic-BF16.gguf"
            if not qwen4_mmproj.is_file() and getattr(a, "gguf_dir", None):
                local_folder = Path(a.gguf_dir)
                custom_folder = local_folder if local_folder.is_dir() else local_folder.parent
                qwen4_mmproj = custom_folder / "mmproj-Qwen4-35B-A3B-heretic-BF16.gguf"
            if qwen4_mmproj.is_file():
                mmproj = qwen4_mmproj
'''
if replacement in text:
    pass
elif needle in text:
    text = text.replace(needle, replacement, 1)
else:
    raise SystemExit(f"Could not locate the Strata Qwen4 image-projector setup point in {setup}")

resolve = '        kind, mmproj = resolve_reader(fam["mmproj"], mmproj, a.models_dir, roots, a.gguf_dir, pin[0], pin[1])\n'
resolved = '''        if qwen4_mmproj is not None and qwen4_mmproj.is_file():
            # This is a model-specific projector, not the pinned Qwen3.8 file;
            # it is already present next to Qwen4 and must not be replaced.
            kind, mmproj = "qwen4-local", qwen4_mmproj
        else:
            kind, mmproj = resolve_reader(fam["mmproj"], mmproj, a.models_dir, roots, a.gguf_dir, pin[0], pin[1])
'''
if resolved not in text:
    if resolve not in text:
        raise SystemExit(f"Could not locate the Strata image-projector resolver in {setup}")
    text = text.replace(resolve, resolved, 1)
setup.write_text(text)
