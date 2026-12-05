import socket
import unittest
from unittest.mock import AsyncMock, Mock, patch

from app.web import PublicOnlyResolver, _validate_public_url


class FakeContent:
    def __init__(self, chunks):
        self.chunks = chunks

    async def iter_chunked(self, _size):
        for chunk in self.chunks:
            yield chunk


class FakeResponse:
    def __init__(self, body=b"", *, status=200, headers=None, charset=None, error=None):
        self.status = status
        self.headers = headers or {"content-type": "text/plain"}
        self.charset = charset
        self.content = FakeContent(body if isinstance(body, list) else [body])
        self.error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return None

    def raise_for_status(self):
        if self.error:
            raise self.error


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.urls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return None

    def get(self, url, **_kwargs):
        self.urls.append(url)
        return self.response


class ValidatePublicUrlTests(unittest.IsolatedAsyncioTestCase):
    def test_rejects_non_http_schemes(self):
        with self.assertRaises(ValueError):
            _validate_public_url("file:///etc/passwd")

    def test_rejects_localhost_without_dns(self):
        with self.assertRaises(ValueError):
            _validate_public_url("http://localhost/page")

    def test_rejects_private_ip(self):
        with self.assertRaises(ValueError):
            _validate_public_url("http://127.0.0.1/page")

    def test_rejects_nonstandard_port(self):
        with self.assertRaises(ValueError):
            _validate_public_url("https://example.com:8080/page")

    def test_rejects_user_info_local_suffixes_and_single_label_hosts(self):
        for url in (
            "https://user@example.com/page",
            "https://user:password@example.com/page",
            "http://printer/page",
            "https://box.local/page",
            "https://box.internal/page",
            "https://box.test/page",
            "http://localhost.localdomain/page",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                _validate_public_url(url)

    def test_accepts_only_global_literal_addresses_and_standard_ports(self):
        self.assertEqual(_validate_public_url("http://93.184.216.34:80/page"), "http://93.184.216.34:80/page")
        self.assertEqual(_validate_public_url("https://[2606:4700:4700::1111]/"), "https://[2606:4700:4700::1111]/")
        for url in ("http://10.0.0.1/", "https://[::1]/"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "non-public"):
                _validate_public_url(url)

    @patch("app.web.asyncio.get_running_loop")
    async def test_resolver_accepts_public_address(self, get_running_loop):
        loop = Mock()
        loop.getaddrinfo = AsyncMock(
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        )
        get_running_loop.return_value = loop
        result = await PublicOnlyResolver().resolve("example.com", 443)
        self.assertEqual(result[0]["host"], "93.184.216.34")
        self.assertIsNone(await PublicOnlyResolver().close())

    @patch("app.web.asyncio.get_running_loop")
    async def test_resolver_rejects_mixed_public_and_private_addresses(self, get_running_loop):
        loop = Mock()
        loop.getaddrinfo = AsyncMock(
            return_value=[
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.5", 443)),
            ]
        )
        get_running_loop.return_value = loop
        with self.assertRaises(OSError):
            await PublicOnlyResolver().resolve("example.com", 443)

    @patch("app.web.asyncio.get_running_loop")
    async def test_resolver_rejects_empty_results_and_wraps_dns_errors(self, get_running_loop):
        loop = Mock()
        loop.getaddrinfo = AsyncMock(return_value=[])
        get_running_loop.return_value = loop
        with self.assertRaisesRegex(OSError, "non-public"):
            await PublicOnlyResolver().resolve("example.com", 443)
        loop.getaddrinfo.side_effect = OSError("private diagnostic")
        with self.assertRaisesRegex(OSError, "Could not resolve public host: example.com"):
            await PublicOnlyResolver().resolve("example.com", 443)
        self.assertNotIn("private diagnostic", str((await self._captured_dns_error(loop))))

    async def _captured_dns_error(self, loop):
        try:
            await PublicOnlyResolver().resolve("example.com", 443)
        except OSError as error:
            return error
        self.fail("expected DNS resolution to fail")

    def test_accepts_public_host_syntax(self):
        self.assertEqual(
            _validate_public_url("https://example.com/article"),
            "https://example.com/article",
        )

    @patch("app.web.aiohttp.TCPConnector")
    @patch("app.web.aiohttp.ClientSession")
    async def test_fetch_page_cleans_html_and_uses_title_fallback(self, client_session, _connector):
        from app import web

        client_session.return_value = FakeClient(FakeResponse(
            b"<html><title>Example title</title><body>Hello <b>world</b>"
            b"<script>secret()</script><nav>menu</nav></body></html>",
            headers={"content-type": "text/html; charset=utf-8"},
        ))
        result = await web.fetch_page("https://example.com/article")
        self.assertEqual(result["title"], "Example title")
        self.assertIn("Hello world", result["text"])
        self.assertNotIn("secret", result["text"])
        self.assertNotIn("menu", result["text"])

        client_session.return_value = FakeClient(FakeResponse(
            b"plain\ntext", headers={"content-type": "text/plain"}
        ))
        with patch.object(web, "MAX_PAGE_CHARS", 5):
            result = await web.fetch_page("https://example.com/plain")
        self.assertEqual(result["title"], "https://example.com/plain")
        self.assertEqual(result["text"], "plain")

    @patch("app.web.aiohttp.TCPConnector")
    @patch("app.web.aiohttp.ClientSession")
    async def test_fetch_page_validates_redirects_and_rejects_unsupported_responses(
        self, client_session, _connector
    ):
        from app import web

        clients = [
            FakeClient(FakeResponse(status=302, headers={"location": "/article"})),
            FakeClient(FakeResponse(b"<p>ok</p>", headers={"content-type": "text/html"})),
        ]
        client_session.side_effect = clients
        result = await web.fetch_page("https://example.com/start")
        self.assertEqual(result["url"], "https://example.com/article")
        self.assertEqual(client_session.call_count, 2)

        client_session.side_effect = None
        client_session.return_value = FakeClient(FakeResponse(b"image", headers={"content-type": "image/png"}))
        with self.assertRaisesRegex(ValueError, "Unsupported page content type: image/png"):
            await web.fetch_page("https://example.com/image")

        client_session.return_value = FakeClient(FakeResponse(
            status=302, headers={"location": "http://127.0.0.1/private"}
        ))
        with self.assertRaisesRegex(ValueError, "non-public"):
            await web.fetch_page("https://example.com/redirect")

    @patch("app.web.aiohttp.TCPConnector")
    @patch("app.web.aiohttp.ClientSession")
    async def test_fetch_page_enforces_size_redirect_and_http_error_limits(
        self, client_session, _connector
    ):
        from app import web

        client_session.return_value = FakeClient(FakeResponse(
            [b"123", b"456"], headers={"content-type": "text/plain"}
        ))
        with patch.object(web, "MAX_RESPONSE_BYTES", 5):
            with self.assertRaisesRegex(ValueError, "1 MB size limit"):
                await web.fetch_page("https://example.com/large")

        client_session.side_effect = [
            FakeClient(FakeResponse(status=302, headers={})),
        ]
        with self.assertRaisesRegex(ValueError, "redirected too many times"):
            await web.fetch_page("https://example.com/no-location")

        client_session.side_effect = None
        client_session.return_value = FakeClient(FakeResponse(
            status=503, error=RuntimeError("upstream status")
        ))
        with self.assertRaisesRegex(RuntimeError, "upstream status"):
            await web.fetch_page("https://example.com/error")


if __name__ == "__main__":
    unittest.main()
