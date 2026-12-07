---
noteId: "d362fe70f1de11f1a8dbef37b03ca7dd"
tags: []

---

# OpenHands prompt budget

The default coding conversation starts with a 32,768-token model context. The
launch override reserves 4,096 tokens for generation, so the input limit is
28,672 tokens. The condenser threshold is 80% of that input limit, or 22,937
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
| Condenser trigger | 22,937 tokens | 80% of the 28,672-token input ceiling. |

The planned total is 28,479 tokens, below the 32,768-token context by 4,289
tokens. This reserves space before the user request is counted; the request and
conversation history still share the aggregate input ceiling. The 8 KB output
limit is per MCP result, not a cap on the sum of every result in a long
conversation; the condenser handles accumulated history.

Run the baseline measurement in the owner OpenHands container:

```sh
docker compose --profile openhands exec -T openhands \
  python /projects/scripts/openhands/measure-openhands-context.py
```

The measurement uses `OpenHands LLM.get_token_count`, the same counter used by
the condenser, and includes the active default profile suffix, native tool
schemas, core MCP schemas, and selected skill text. Strata currently does not
expose its Qwen tokenizer endpoint, so the SDK count is internally consistent
but is not an exact Qwen chat-template count. The report sets
`model_tokenizer_exact` to `false` until a matching tokenizer is configured;
the model-quality release gate remains open until the prompt is checked with
the exact Qwen tokenizer and benchmark/live-task comparisons are recorded.
