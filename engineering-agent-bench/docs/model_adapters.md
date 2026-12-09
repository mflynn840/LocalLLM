# Models

Model configurations are YAML files in `configs/models/`. `backend` is `fake` or `openai`; llama.cpp, Ollama, vLLM and other servers may work through their OpenAI-compatible endpoints, but have not been independently verified. Record `revision` and `quantization` when known. The server must support chat-completion tool calls and return `usage.prompt_tokens` and `usage.completion_tokens`.

Use `stream: true` only if the server emits OpenAI-compatible SSE chunks and usage, including a final `[DONE]`. Interrupted streams fail instead of being treated as complete. TTFT includes network and scheduling; it is not pure prefill time. Prefill and decode throughput are currently unavailable, not zero. Retries are disabled by default; `max_retries` enables deterministic bounded backoff for connection failures, 429s, and server errors. Failed-request token consumption is recorded as unknown when not reported and cannot be enforced exactly.

`seed` and `top_k` require explicit entries in `capabilities`. Configured temperature, top-p, and presence penalty are sent directly. Unsupported backend-specific settings are not assumed. Context compaction serializes messages and enabled tool schemas to UTF-8 and budgets those bytes against `context_window_bytes - output_reserve_bytes`; the separate `context_window_tokens` field records the server's hard context ceiling. This keeps every local preflight limit in bytes, while server usage remains the authoritative token count. The byte estimate is conservative for ordinary text but is not an exact chat-template tokenizer or a guarantee against server-side context overflow.

The checked-in Qwen4 Heretic profile targets the loaded Q6_K model with a
200,000-token server ceiling. Its 200,000-byte serialized-input ceiling and
32,768-byte output reserve are deliberately budgeted in bytes; `max_tokens`
still caps generated output at 8,192 model tokens. Sampling uses temperature
0.4, top-p 0.95, top-k 20, and presence penalty 0.3. The presence penalty
applies within a generated response; cross-turn tool-call loops are handled by
the separate fuzzy repetition detector.

The built-in synchronous API uses asynchronous HTTP internally to enforce a total per-request deadline and to cancel requests when a cancellation marker is observed. Third-party backends may be registered in the `engineering_bench.models` entry-point group and must return normalized choices, usage and `_bench_usage_source` (`server` or `estimate`). Their own timeout and cancellation behavior is their responsibility.
