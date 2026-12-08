#!/usr/bin/env python3
"""Fetch and validate the OpenRouter model catalog without writing API keys."""
import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

MODELS_URL = "https://openrouter.ai/api/v1/models"
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+-]*/[A-Za-z0-9][A-Za-z0-9._:+-]*$")


def fetch_models(api_key: str) -> list[dict[str, str]]:
    request = urllib.request.Request(MODELS_URL, headers={"Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f"Could not fetch the OpenRouter model catalog: {error}") from error
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise SystemExit("OpenRouter returned an invalid model catalog.")
    models = []
    for row in rows:
        model_id = row.get("id") if isinstance(row, dict) else None
        if not isinstance(model_id, str) or not MODEL_ID.fullmatch(model_id):
            continue
        name = row.get("name") if isinstance(row.get("name"), str) else model_id
        models.append({"id": model_id, "name": name})
    if not models:
        raise SystemExit("OpenRouter returned no valid chat model identifiers.")
    return sorted({item["id"]: item for item in models}.values(), key=lambda item: item["id"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY is required to fetch OpenRouter models.")
    models = fetch_models(api_key)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"models": models}, indent=2) + "\n", encoding="utf-8")
    os.chmod(args.output, 0o600)
    print(f"Fetched {len(models)} OpenRouter models.")


if __name__ == "__main__":
    main()
