"""Load the vendored upstream Blender addon in the isolated Xvfb session."""

from __future__ import annotations

import runpy
from pathlib import Path


ADDON = Path("/opt/mcp-for-blender/upstream/src/blender_mcp/bundled/addon.py")
namespace = runpy.run_path(str(ADDON))
namespace["register"]()

