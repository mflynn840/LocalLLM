#!/usr/bin/env python3
"""Add a prompt-count endpoint that follows Strata's OpenAI chat template."""

from __future__ import annotations

import sys
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    if source.count(old) != 1:
        raise SystemExit(f"Could not apply OpenAI tokenizer patch: expected one {label} anchor")
    return source.replace(old, new, 1)


path = Path(sys.argv[1]).resolve()
source = path.read_text()

source = replace_once(
    source,
    'if path in ("/v1/chat/completions", "/v1/messages", "/v1/responses"):\n'
    '                    check_model = getattr(svc, "check_model", None)',
    'if path in ("/v1/chat/completions", "/v1/chat/completions/count_tokens", '
    '"/v1/messages", "/v1/responses"):\n'
    '                    check_model = getattr(svc, "check_model", None)',
    "model validation route",
)

source = replace_once(
    source,
    'elif path == "/v1/chat/completions":\n'
    '                    self._openai(req)\n'
    '                elif path == "/v1/messages":',
    'elif path == "/v1/chat/completions/count_tokens":\n'
    '                    self._count_openai_tokens(req)\n'
    '                elif path == "/v1/chat/completions":\n'
    '                    self._openai(req)\n'
    '                elif path == "/v1/messages":',
    "request dispatch",
)

method = '''        def _count_openai_tokens(self, req):
            """Count the OpenAI chat prompt with the exact template used by /v1/chat/completions."""
            req = svc.with_shared(req, "openai")
            if req.get("strata_mcp") is True:
                raise ValueError("exact prompt counting does not support dynamic strata_mcp tools")
            messages, tools, kw = openai_to_messages(req)
            require_messages(messages)
            self._no_local_images(messages)
            if tool_choice_of(req.get("tool_choice"))[0] == "none":
                tools = None
            messages, _validator = prepare_format(req.get("response_format"), messages, with_tools=bool(tools))
            svc.reasoning_budget(req)
            stop_strings(req)
            check_request_sampling(req)
            force = svc.force_text(forced_call(req.get("tool_choice"), tools))
            ids = svc.encode_prompt(messages, tools, kw, store=False)
            if force and (not thinking_enabled(kw) or svc.inkling):
                ids = ids + svc.tok.encode(force, parse_special=True)
            self._json(200, {"prompt_tokens": len(ids), "max_model_len": int(getattr(svc.engine, "max_context", 0) or 0)})

'''
source = replace_once(
    source,
    '        def _anthropic(self, req):\n',
    method + '        def _anthropic(self, req):\n',
    "count method insertion",
)

path.write_text(source)
