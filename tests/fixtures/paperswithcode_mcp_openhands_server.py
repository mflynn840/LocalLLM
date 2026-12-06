"""Run the vendored Papers With Code MCP with deterministic API responses."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path
from urllib.parse import parse_qs, urlparse


source_root = Path(os.environ["PAPERSWITHCODE_MCP_SOURCE"])
sys.path.insert(0, str(source_root))

# PyPDF2 is only used by read_paper_from_url. Keep this schema and search
# integration probe independent of optional PDF parsing packages.
if "PyPDF2" not in sys.modules:
    pdf_module = types.ModuleType("PyPDF2")
    pdf_module.PdfReader = object
    sys.modules["PyPDF2"] = pdf_module

from mcp_paperswithcode import server as paperswithcode  # noqa: E402


class _Response:
    def __init__(self, payload: dict):
        self.payload = payload

    def json(self):
        return self.payload


class _AsyncClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, url: str):
        parsed = urlparse(url)
        if parsed.path != "/api/v1/papers/":
            raise AssertionError(f"Unexpected Papers With Code API path: {parsed.path}")
        title = parse_qs(parsed.query).get("title", [""])[0]
        if not title:
            raise AssertionError("search_papers did not forward the title argument")
        return _Response({
            "results": [{
                "id": "openhands-mcp-integration",
                "title": "OpenHands MCP integration paper",
                "query": title,
            }],
            "next": None,
        })


paperswithcode.httpx.AsyncClient = _AsyncClient
paperswithcode.mcp.run(transport="stdio")
