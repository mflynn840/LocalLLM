"""Resolve trusted, installed entry-point plugins without global mutable registries."""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import Any


def resolve(group: str, name: str) -> Any:
    matches = list(entry_points(group=group, name=name))
    if len(matches) != 1:
        raise ValueError(
            f"expected one installed {group} plugin named {name}; found {len(matches)}"
        )
    return matches[0].load()
