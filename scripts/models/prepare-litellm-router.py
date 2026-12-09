#!/usr/bin/env python3
"""Generate the OpenHands LiteLLM catalog for the selected context ceiling."""
import argparse
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTEXT_STEPS = (
    4096, 8192, 16384, 32768, 49152, 65536, 81920, 98304, 100000,
    131072, 163840, 196608, 200000, 229376, 245760, 250000,
)


def read_catalog():
    models = []
    for line in (ROOT / "config/models.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("|")
        alias = fields[0]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", alias):
            raise ValueError(f"Invalid model alias in catalog: {alias!r}")
        if len(fields) not in (5, 6, 7):
            raise ValueError(f"Invalid model catalog row: {line!r}")
        default_quant = fields[4]
        quants = fields[5].split(",") if len(fields) >= 6 and fields[5] else [default_quant]
        models.append((alias, default_quant, quants))
    if not models:
        raise ValueError("The model catalog is empty.")
    return models


def read_openrouter_catalog(path: Path) -> list[str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload["models"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid OpenRouter catalog: {path}") from error
    models = [row.get("id") for row in rows if isinstance(row, dict)]
    if not models or any(not isinstance(model, str) or "/" not in model for model in models):
        raise ValueError("OpenRouter catalog contains no valid model IDs.")
    return sorted(set(models))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", type=int, required=True, help="Maximum selectable context")
    parser.add_argument("--only-model", default="", help="Restrict routes to this model alias")
    parser.add_argument("--openrouter-catalog", type=Path, help="Generated OpenRouter catalog JSON")
    parser.add_argument("--openrouter-default-model", default="", help="OpenRouter model ID for local-model")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.context < 4096:
        raise SystemExit("Context must be at least 4096 tokens.")

    contexts = [value for value in CONTEXT_STEPS if value <= args.context]
    if args.context not in contexts:
        contexts.append(args.context)
    contexts = sorted(set(contexts))
    routed_models = ["local-model"]
    openrouter_models = []
    if args.openrouter_catalog:
        openrouter_models = read_openrouter_catalog(args.openrouter_catalog)
        if not args.openrouter_default_model:
            raise SystemExit("--openrouter-default-model is required with --openrouter-catalog")
        if args.openrouter_default_model != "auto" and args.openrouter_default_model not in openrouter_models:
            raise SystemExit("Selected OpenRouter model is not present in the fetched catalog.")
    if not openrouter_models:
        models = read_catalog()
        if args.only_model:
            models = [entry for entry in models if entry[0] == args.only_model]
            if not models:
                raise SystemExit(f"Unknown model alias: {args.only_model}")
        for alias, default_quant, quants in models:
            for quant in quants:
                for context in contexts:
                    routed_models.append(f"openhands-{alias}-q{quant}-ctx{context}")
                    if quant == default_quant:
                        routed_models.append(f"openhands-{alias}-ctx{context}")

    request_timeout = max(500, int(os.environ.get("OPENHANDS_LLM_TIMEOUT", "500"))) + 5

    lines = [
        "model_list:",
        *([
            f"  - model_name: {name}\n"
            "    litellm_params:\n"
            f"      model: openai/{name}\n"
            "      api_base: os.environ/OPENHANDS_QUEUE_API_BASE\n"
            "      api_key: os.environ/LLAMA_API_KEY\n"
            f"      timeout: {request_timeout}\n"
            f"      stream_timeout: {request_timeout}\n"
            "      num_retries: 0"
            for name in routed_models
        ] if not openrouter_models else [
            "  - model_name: local-model\n"
            "    litellm_params:\n"
            f"      model: openrouter/{args.openrouter_default_model}\n"
            "      api_base: https://openrouter.ai/api/v1\n"
            "      api_key: os.environ/OPENROUTER_API_KEY\n"
            f"      timeout: {request_timeout}\n"
            f"      stream_timeout: {request_timeout}\n"
            "      num_retries: 0",
            *[
                f"  - model_name: {name}\n"
                "    litellm_params:\n"
                f"      model: openrouter/{name}\n"
                "      api_base: https://openrouter.ai/api/v1\n"
                "      api_key: os.environ/OPENROUTER_API_KEY\n"
                f"      timeout: {request_timeout}\n"
                f"      stream_timeout: {request_timeout}\n"
                "      num_retries: 0"
                for name in openrouter_models
            ],
        ]),
        "",
        "general_settings:",
        "  master_key: os.environ/LITELLM_MASTER_KEY",
        "  database_url: os.environ/DATABASE_URL",
        "",
        "litellm_settings:",
        '  callbacks: ["openhands_chat.openhands_chat"]',
        f"  request_timeout: {request_timeout}",
        "  num_retries: 0",
        "  max_internal_user_budget: 5",
        "  upperbound_key_generate_params:",
        "    max_budget: 5",
        "    budget_duration: 30d",
        "    duration: 30d",
        "",
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
