# OpenHands prompt budget

The default Qwen4 conversation requests a 200,000-token model context. The
launch override reserves 4,096 tokens for generation, so the input limit is
195,904 tokens. The condenser threshold is 80% of that input limit, or 156,723
tokens. The default profile pins its native tools to `terminal`, `file_editor`,
`task_tracker`, and `switch_llm`; the launch selector adds the core file and
repository MCPs plus the three-tool `lazy-tools` discovery facade. CAD,
printer, research, Unity, and browser MCP schemas remain task-selected.

| Component | Budget | Enforcement |
|---|---:|---|
| System prompt, enabled schemas, and selected skill text | 13,107 tokens | Measured by `measure-openhands-context.py`; it exits nonzero if the baseline exceeds the budget. |
| Initial user request | 3,276 tokens | Planning target; it shares the aggregate input ceiling. |
| One MCP result | 8,000 serialized UTF-8 bytes, conservatively budgeted as 8,000 tokens | First-party MCP wrappers truncate deterministically and report `output_truncated`, `output_limit_bytes`, and `omitted_items`. |
| Generated response | 4,096 tokens | Set as `max_output_tokens` for the selected conversation context. |
| Condenser trigger | 156,723 tokens | 80% of the 195,904-token input ceiling. |

The planned base total is 28,479 tokens, below the 200,000-token context by
171,521 tokens. This is a baseline prompt budget, not a target to fill; the
request and
conversation history still share the aggregate input ceiling. The 8 KB output
limit is per MCP result, not a cap on the sum of every result in a long
conversation; the condenser handles accumulated history.

Run the baseline measurement in the owner OpenHands container:

```sh
docker compose --profile openhands exec -T openhands \
  python /projects/scripts/openhands/measure-openhands-context.py
```

The measurement and condenser use `OpenHands LLM.get_token_count`. For Qwen4 on
Strata, a launch patch sends the SDK's formatted OpenAI messages and tool
schemas to Strata's `/v1/chat/completions/count_tokens` endpoint. The endpoint
uses the same chat template and loaded model tokenizer as generation without
occupying an inference slot. Unsupported multimodal content falls back to the
SDK estimator and is reported in `token_counter_status`. The measurement
includes the active default profile suffix, native tool schemas, core MCP
schemas, and selected skill text. `model_tokenizer_exact` is true only when
every measured count came from the Strata Qwen endpoint.
