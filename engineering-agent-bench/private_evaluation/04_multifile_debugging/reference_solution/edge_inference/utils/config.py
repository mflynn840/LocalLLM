from __future__ import annotations

from typing import Any


def merge_config(
    defaults: dict[str, Any], file_values: dict[str, Any], cli_values: dict[str, Any]
) -> dict[str, Any]:
    merged = dict(defaults)
    merged.update(file_values)
    merged.update(cli_values)
    return merged
