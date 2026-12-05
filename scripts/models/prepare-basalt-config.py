#!/usr/bin/env python3
"""Generate a Basalt server config for the selected GGUF model pack."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--quant", required=True)
    parser.add_argument("--context", type=int, required=True)
    parser.add_argument("--model-path", required=True, help="Path visible inside the container")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.model, args.quant) not in {
        ("qwen3.8-flash-next", "IQ3_XXS"),
        ("qwen4-35b-a3b-heretic", "IQ4_XS"),
    }:
        raise SystemExit("Basalt supports qwen3.8-flash-next:IQ3_XXS and qwen4-35b-a3b-heretic:IQ4_XS.")
    if args.context < 4096:
        raise SystemExit("Context must be at least 4096 tokens.")
    config = {
        "version": 2,
        "models": [{
            "alias": args.model,
            "model": args.model_path,
            "gpu": "0",
            "kv": "int8",
            "max-context": args.context,
            "vision": "dynamic" if args.model == "qwen4-35b-a3b-heretic" else "off",
        }],
        "engine": {"resident-experts": True, "vram-reserve-mib": 700},
        "server": {"host": "0.0.0.0", "port": 8080},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
