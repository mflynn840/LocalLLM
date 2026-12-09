from __future__ import annotations

import json

import pytest

from engineering_bench.qwen_tokenizer import QwenTokenCounter, TokenizerError


def test_counter_uses_strata_openai_template_and_returns_prompt_tokens(monkeypatch):
    import urllib.request

    observed = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, _limit):
            return json.dumps({"prompt_tokens": 47}).encode()

    def fake_urlopen(request, timeout):
        observed["url"] = request.full_url
        observed["headers"] = dict(request.header_items())
        observed["payload"] = json.loads(request.data)
        observed["timeout"] = timeout
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    counter = QwenTokenCounter(
        "http://127.0.0.1:18102/v1/chat/completions/count_tokens",
        "qwen4-35b-a3b-heretic",
        "private-test-key",
    )
    count = counter.count(
        [
            {"role": "system", "content": "Do the task."},
            {"role": "user", "content": "test prompt"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "finish", "arguments": "{}"},
                    }
                ],
            },
        ],
        [
            {
                "type": "function",
                "function": {"name": "finish", "parameters": {"type": "object"}},
            }
        ],
    )

    assert count == 47
    assert observed["url"].endswith("/v1/chat/completions/count_tokens")
    assert observed["payload"]["messages"][0]["role"] == "system"
    assert observed["payload"]["tools"][0]["function"]["name"] == "finish"
    assert observed["headers"]["X-api-key"] == "private-test-key"
    assert observed["headers"]["Authorization"] == "Bearer private-test-key"


def test_counter_does_not_accept_malformed_server_count(monkeypatch):
    import urllib.request

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, _limit):
            return b'{"prompt_tokens":"47"}'

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_args, **_kwargs: Response())
    counter = QwenTokenCounter("http://127.0.0.1:18102/count", "qwen", "key")
    with pytest.raises(TokenizerError, match="malformed"):
        counter.count([{"role": "user", "content": "test"}])
