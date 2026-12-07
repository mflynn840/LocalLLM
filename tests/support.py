"""Shared helpers used by tests that load repository scripts directly."""

from __future__ import annotations

import importlib.util
from importlib.machinery import SourceFileLoader
import sys
from pathlib import Path
from types import ModuleType


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_repo_module(module_name: str, *relative_path: str) -> ModuleType:
    """Load a script by repository-relative path and register it while executing."""
    source = REPO_ROOT.joinpath(*relative_path)
    spec = importlib.util.spec_from_file_location(module_name, source)
    if spec is None or spec.loader is None:
        loader = SourceFileLoader(module_name, str(source))
        spec = importlib.util.spec_from_loader(module_name, loader)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {source}")

    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(module_name)
    sys.modules[module_name] = module
    service_path = str(source.parent)
    inserted_path = service_path not in sys.path
    if inserted_path:
        sys.path.insert(0, service_path)
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = previous
        raise
    finally:
        if inserted_path:
            sys.path.remove(service_path)
    return module
