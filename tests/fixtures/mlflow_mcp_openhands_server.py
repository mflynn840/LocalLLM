"""Run the vendored MLflow MCP with a deterministic tracking-client stub.

This test-only adapter lets OpenHands exercise the real upstream MCP tool
definitions without installing MLflow or writing to a developer's tracking
server.
"""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path


class _Experiment:
    name = "openhands-integration"
    experiment_id = "test-experiment-42"


class _MlflowClient:
    def search_experiments(self, *args, **kwargs):
        return [_Experiment()]


mlflow = types.ModuleType("mlflow")
mlflow.set_tracking_uri = lambda _uri: None
tracking = types.ModuleType("mlflow.tracking")
tracking.MlflowClient = _MlflowClient
mlflow.tracking = tracking
sys.modules["mlflow"] = mlflow
sys.modules["mlflow.tracking"] = tracking

# The upstream package targets the MCP SDK 1.x FastMCP import. OpenHands' SDK
# test environment may have MCP 2.x, which renamed FastMCP to MCPServer. The
# API used by this server is compatible, so bridge that import for this test.
try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer
else:
    fastmcp = types.ModuleType("mcp.server.fastmcp")
    fastmcp.FastMCP = MCPServer
    sys.modules["mcp.server.fastmcp"] = fastmcp
    import mcp.server

    mcp.server.fastmcp = fastmcp


source = Path(os.environ["OPENHANDS_MLFLOW_MCP_SOURCE"])
sys.path.insert(0, str(source))

from mlflow_mcp.server import main  # noqa: E402


if __name__ == "__main__":
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        raise SystemExit("MLFLOW_TRACKING_URI must be set for the integration probe")
    main()
