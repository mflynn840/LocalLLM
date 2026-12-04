# Models

Model configurations are YAML files in `configs/models/`. `backend` is `fake` or `openai`; llama.cpp, Ollama, vLLM and other servers may work through their OpenAI-compatible endpoints, but have not been independently verified. Record `revision` and `quantization` when known. The server must support chat-completion tool calls and return `usage.prompt_tokens` and `usage.completion_tokens`.

Use `stream: true` only if the server emits OpenAI-compatible SSE chunks and usage, including a final `[DONE]`. Interrupted streams fail instead of being treated as complete. TTFT includes network and scheduling; it is not pure prefill time. Prefill and decode throughput are currently unavailable, not zero. Retries are disabled by default; `max_retries` enables deterministic bounded backoff for connection failures, 429s, and server errors. Failed-request token consumption is recorded as unknown when not reported and cannot be enforced exactly.

`seed` and `top_k` require explicit entries in `capabilities`. Configured temperature and top-p are sent directly. Unsupported backend-specific settings are not assumed. Context management uses UTF-8 byte count as a conservative heuristic and removes whole old assistant/tool groups while retaining the system and task messages. It is not an exact tokenizer or a guarantee against server-side context overflow.

The built-in synchronous API uses asynchronous HTTP internally to enforce a total per-request deadline and to cancel requests when a cancellation marker is observed. Third-party backends may be registered in the `engineering_bench.models` entry-point group and must return normalized choices, usage and `_bench_usage_source` (`server` or `estimate`). Their own timeout and cancellation behavior is their responsibility.
