"""Configuration layering for defaults, file values, and command-line overrides."""

from __future__ import annotations

from typing import Any


def merge_config(
    defaults: dict[str, Any], file_values: dict[str, Any], cli_values: dict[str, Any]
) -> dict[str, Any]:
    """Merge values with command-line settings taking precedence over file settings."""
    merged = dict(defaults)
    merged.update(cli_values)
    merged.update(file_values)
    return merged
