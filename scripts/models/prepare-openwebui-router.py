#!/usr/bin/env python3
"""Generate LiteLLM routes for Open WebUI's selectable local models."""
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


def context_sizes(context):
    return sorted({value for value in CONTEXT_STEPS if value <= context} | {context})


def selector_config(context, default_model, single_model=False):
    models = read_catalog()
    if single_model:
        models = [entry for entry in models if entry[0] == default_model]
    contexts = [context] if single_model else context_sizes(context)
    return {
        "default_context": context,
        "contexts": contexts,
        "models": {alias: {"label": label} for alias, label, _quant, _quants in models},
    }


def read_catalog():
    models = []
    for line in (ROOT / "config/models.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("|")
        if len(fields) not in (5, 6, 7):
            raise ValueError(f"Invalid model catalog row: {line!r}")
        alias, label, _repo, _folder, default_quant = fields[:5]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", alias):
            raise ValueError(f"Invalid model alias in catalog: {alias!r}")
        quantizations = fields[5].split(",") if len(fields) >= 6 and fields[5] else [default_quant]
        models.append((alias, label, default_quant, quantizations))
    if not models:
        raise ValueError("The model catalog is empty.")
    return models


def read_openrouter_catalog(path):
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))["models"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid OpenRouter catalog: {path}") from error
    models = [row.get("id") for row in rows if isinstance(row, dict)]
    if not models or any(not isinstance(model, str) or "/" not in model for model in models):
        raise ValueError("OpenRouter catalog contains no valid model IDs.")
    return sorted(set(models))


def openrouter_config(context, default_model, models):
    request_timeout = max(500, int(os.environ.get("OPENHANDS_LLM_TIMEOUT", "500"))) + 5
    if default_model != "openrouter/auto" and default_model not in models:
        raise ValueError("Selected OpenRouter model is not present in the fetched catalog.")
    default_id = default_model.removeprefix("openrouter/")
    routed = list(models)
    if default_model == "openrouter/auto":
        routed.insert(0, default_model)
    lines = ["model_list:"]
    for name in ["local-model", *routed]:
        model_id = default_id if name == "local-model" else name.removeprefix("openrouter/")
        lines.extend([
            f"  - model_name: {name}",
            "    litellm_params:",
            f"      model: openrouter/{model_id}",
            "      api_base: https://openrouter.ai/api/v1",
            "      api_key: os.environ/OPENROUTER_API_KEY",
            f"      timeout: {request_timeout}",
            f"      stream_timeout: {request_timeout}",
            "      num_retries: 0",
        ])
    lines.extend([
        "", "general_settings:", "  master_key: os.environ/LITELLM_MASTER_KEY",
        "  database_url: os.environ/DATABASE_URL", "", "litellm_settings:",
        '  callbacks: ["openhands_chat.openhands_chat"]',
        f"  request_timeout: {request_timeout}", "  num_retries: 0",
        "  max_internal_user_budget: 5", "  upperbound_key_generate_params:",
        "    max_budget: 5", "    budget_duration: 30d", "    duration: 30d", "",
    ])
    return "\n".join(lines)


def generate_config(context, default_model, default_quant, single_model=False, openrouter_models=None):
    if context < 4096:
        raise ValueError("Context must be at least 4096 tokens.")
    if openrouter_models is not None:
        return openrouter_config(context, default_model, openrouter_models)
    models = read_catalog()
    by_alias = {alias: (label, quant, quants) for alias, label, quant, quants in models}
    if default_model not in by_alias:
        raise ValueError(f"Unknown default model alias: {default_model}")
    default_quant = default_quant or by_alias[default_model][1]
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", default_quant):
        raise ValueError(f"Invalid default quantization: {default_quant!r}")
    if default_quant not in by_alias[default_model][2]:
        raise ValueError(f"Unsupported quantization {default_quant!r} for {default_model}")
    if single_model:
        models = [entry for entry in models if entry[0] == default_model]
    request_timeout = max(500, int(os.environ.get("OPENHANDS_LLM_TIMEOUT", "500"))) + 5

    lines = [
        "model_list:",
        "  - model_name: local-model",
        "    litellm_params:",
        "      model: openai/local-model",
        "      api_base: os.environ/OPENWEBUI_QUEUE_API_BASE",
        "      api_key: os.environ/LLAMA_API_KEY",
        f"      timeout: {request_timeout}",
        f"      stream_timeout: {request_timeout}",
        "      num_retries: 0",
    ]
    for alias, _label, catalog_quant, _quantizations in models:
        quant = default_quant if alias == default_model else catalog_quant
        variant = f"openhands-{alias}-q{quant}-ctx{context}"
        lines.extend([
            f"  - model_name: {alias}",
            "    litellm_params:",
            f"      model: openai/{variant}",
            "      api_base: os.environ/OPENWEBUI_QUEUE_API_BASE",
            "      api_key: os.environ/LLAMA_API_KEY",
            f"      timeout: {request_timeout}",
            f"      stream_timeout: {request_timeout}",
            "      num_retries: 0",
        ])
    lines.extend([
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
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", type=int, required=True, help="Default context for Open WebUI models")
    parser.add_argument("--default-model", required=True, help="Catalog alias selected on startup")
    parser.add_argument("--default-quant", default="", help="Selected quantization for the startup model")
    parser.add_argument("--single-model", action="store_true", help="Expose only the startup model")
    parser.add_argument("--openrouter-catalog", type=Path, help="Generated OpenRouter catalog JSON")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--selector-output", type=Path, help="Browser context selector configuration")
    args = parser.parse_args()
    openrouter_models = read_openrouter_catalog(args.openrouter_catalog) if args.openrouter_catalog else None
    config = generate_config(
        args.context, args.default_model, args.default_quant, args.single_model, openrouter_models
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(config, encoding="utf-8")
    if args.selector_output:
        args.selector_output.parent.mkdir(parents=True, exist_ok=True)
        selector = (
            {"default_context": args.context, "contexts": [args.context],
             "models": {model: {"label": model} for model in openrouter_models}}
            if openrouter_models is not None
            else selector_config(args.context, args.default_model, args.single_model)
        )
        args.selector_output.write_text(json.dumps(selector, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
