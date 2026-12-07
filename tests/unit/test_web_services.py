"""Tests for the local search MCP and authenticated web loader routes."""

from __future__ import annotations

import json
import unittest
from unittest.mock import AsyncMock, patch

from tests.support import load_repo_module


search = load_repo_module("local_search_mcp_tests", "services", "web-tools", "app", "search_mcp.py")
loader = load_repo_module("web_loader_tests", "services", "web-tools", "app", "web_loader.py")


class SearchMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_validates_query_and_clamps_result_count(self):
        for query in ("  ", "x" * 501):
            with self.subTest(length=len(query)), self.assertRaises(ValueError):
                await search.search_web(query)

        payload = json.dumps({"results": [
            {"title": "first", "url": "https://one", "content": "snippet one"},
            {"title": "second", "url": "https://two", "content": "snippet two"},
        ]}).encode()

        class Response:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def raise_for_status(self):
                return None

            async def aiter_bytes(self):
                yield payload

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, method, url, params):
                self.method = method
                self.url, self.params = url, params
                return Response()

        client = Client()
        with patch.object(search.httpx, "AsyncClient", return_value=client) as factory:
            result = json.loads(await search.search_web("  qdrant  ", count=100))
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(result["results"][0]["snippet"], "snippet one")
        self.assertFalse(result["truncated"])
        self.assertEqual(factory.call_args.kwargs["timeout"], 20.0)
        self.assertEqual(client.method, "GET")

    async def test_search_http_errors_propagate_and_fetch_url_serializes_page(self):
        class FailureResponse:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def raise_for_status(self):
                raise search.httpx.HTTPError("down")

            async def aiter_bytes(self):
                if False:
                    yield b""

        class FailingClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            def stream(self, *_args, **_kwargs):
                return FailureResponse()

        with patch.object(search.httpx, "AsyncClient", return_value=FailingClient()), self.assertRaises(search.httpx.HTTPError):
            await search.search_web("query")
        with patch.object(search, "fetch_page", new=AsyncMock(return_value={"title": "page", "text": "body"})):
            self.assertEqual(json.loads(await search.fetch_url("https://public.example")), {"title": "page", "text": "body"})


class WebLoaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_load_request_limits_url_count_and_authentication(self):
        with self.assertRaises(ValueError):
            loader.LoadRequest(urls=[])
        with self.assertRaises(ValueError):
            loader.LoadRequest(urls=["https://example.test"] * 21)
        request = loader.LoadRequest(urls=["https://example.test"])
        for key, authorization in (("", "Bearer good"), ("good", "Bearer wrong"), ("good", None)):
            with patch.dict(loader.os.environ, {"WEB_LOADER_API_KEY": key}):
                with self.subTest(key=key, authorization=authorization), self.assertRaises(loader.HTTPException) as error:
                    await loader.load_pages(request, authorization)
                self.assertEqual(error.exception.status_code, 401)

    async def test_load_pages_returns_source_metadata_and_translates_fetch_errors(self):
        request = loader.LoadRequest(urls=["https://one.example", "https://two.example"])
        async_fetch = AsyncMock(side_effect=[
            {"title": "One", "text": "first body"},
            {"title": "Two", "text": "second body"},
        ])
        with patch.dict(loader.os.environ, {"WEB_LOADER_API_KEY": "secret"}), \
             patch.object(loader, "fetch_page", async_fetch):
            pages = await loader.load_pages(request, "Bearer secret")
        self.assertEqual(pages[0], {"page_content": "first body", "metadata": {"source": "https://one.example", "title": "One"}})
        self.assertEqual(async_fetch.await_count, 2)

        for failure in (ValueError("bad url"), loader.aiohttp.ClientError("network"), TimeoutError("slow")):
            with patch.dict(loader.os.environ, {"WEB_LOADER_API_KEY": "secret"}), \
                 patch.object(loader, "fetch_page", AsyncMock(side_effect=failure)):
                with self.subTest(failure=type(failure).__name__), self.assertRaises(loader.HTTPException) as error:
                    await loader.load_pages(request, "Bearer secret")
                self.assertEqual(error.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
