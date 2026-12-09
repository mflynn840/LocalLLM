from __future__ import annotations

import json
from unittest.mock import patch

from services.openhands.qwen_token_count import count_qwen_tokens, install_exact_qwen_token_count


MODEL = "qwen4-35b-a3b-heretic"
SCHEMA = {"type": "object", "properties": {"command": {"type": "string"}}}
OPENAI_TOOL = {
    "type": "function",
    "function": {"name": "terminal", "description": "Run a shell command.", "parameters": SCHEMA},
}


def test_counter_posts_unmodified_openai_messages_and_tools(monkeypatch):
    monkeypatch.setenv("OPENHANDS_MODEL_SERVER_URL", "http://strata-server:8080")
    monkeypatch.setenv("OPENHANDS_MODEL_SERVER_API_KEY", "test-key")
    monkeypatch.setenv("OPENHANDS_DEFAULT_MODEL_ALIAS", MODEL)
    captured = {}
    messages = [
        {"role": "user", "content": "Run ls."},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call-1",
                "type": "function",
                "function": {"name": "terminal", "arguments": '{"command":"ls"}'},
            }],
        },
        {"role": "tool", "tool_call_id": "call-1", "content": "README.md"},
    ]

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            return b'{"prompt_tokens":177,"max_model_len":250000}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data)
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return Response()

    with patch("services.openhands.qwen_token_count.urllib.request.urlopen", fake_urlopen):
        count = count_qwen_tokens(
            messages,
            [OPENAI_TOOL],
            reasoning_effort="medium",
            extended_thinking_budget=16384,
        )

    assert count == 177
    assert captured["url"] == "http://strata-server:8080/v1/chat/completions/count_tokens"
    assert captured["payload"]["messages"] == messages
    assert captured["payload"]["tools"] == [OPENAI_TOOL]
    assert captured["payload"]["reasoning_effort"] == "medium"
    assert captured["payload"]["extended_thinking_budget"] == 16384
    assert captured["headers"]["X-api-key"] == "test-key"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["timeout"] == 5


def test_counter_returns_none_if_server_does_not_return_openai_prompt_tokens(monkeypatch):
    monkeypatch.setenv("OPENHANDS_MODEL_SERVER_URL", "http://strata-server:8080")
    monkeypatch.setenv("OPENHANDS_MODEL_SERVER_API_KEY", "test-key")
    monkeypatch.setenv("OPENHANDS_DEFAULT_MODEL_ALIAS", MODEL)

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            return b'{"input_tokens":177}'

    with patch(
        "services.openhands.qwen_token_count.urllib.request.urlopen",
        lambda *_args, **_kwargs: Response(),
    ):
        assert count_qwen_tokens([{"role": "user", "content": "test"}]) is None


def test_non_qwen_models_do_not_call_the_qwen_counter(monkeypatch):
    monkeypatch.setenv("OPENHANDS_DEFAULT_MODEL_ALIAS", "other-model")
    monkeypatch.setenv("MODEL_QUEUE_BACKEND_ALIAS", "other-model")
    with patch("services.openhands.qwen_token_count.urllib.request.urlopen") as request:
        assert count_qwen_tokens([{"role": "user", "content": "hi"}]) is None
    request.assert_not_called()


def test_sdk_counter_uses_exact_endpoint_then_falls_back_for_other_models(monkeypatch):
    monkeypatch.setenv("MODEL_QUEUE_BACKEND_ALIAS", MODEL)

    class FakeLLM:
        model = f"litellm_proxy/openhands-{MODEL}-qQ6_K-ctx200000"
        reasoning_effort = "medium"
        extended_thinking_budget = 16384

        @staticmethod
        def format_messages_for_llm(messages):
            return messages

        @staticmethod
        def should_mock_tool_calls(_tools):
            return False

        @staticmethod
        def get_token_count(*_args):
            return 9

    install_exact_qwen_token_count(FakeLLM)
    with patch("services.openhands.qwen_token_count.count_qwen_tokens", return_value=123) as counter:
        assert FakeLLM().get_token_count([{"role": "user", "content": "hi"}]) == 123
    assert counter.call_args.kwargs["reasoning_effort"] == "medium"
    assert counter.call_args.kwargs["extended_thinking_budget"] == 16384

    class OtherLLM(FakeLLM):
        model = "litellm_proxy/other-model"

        @staticmethod
        def get_token_count(*_args):
            return 7

    assert OtherLLM().get_token_count([{"role": "user", "content": "hi"}]) == 7
