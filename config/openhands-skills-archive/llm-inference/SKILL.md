---
name: llm-inference
description: Use for llm inference; Inspect model format, tokenizer and context budget.
---

Identify model architecture, quantization, tokenizer, chat template, backend version and context allocation. Check model capabilities and actual endpoint behavior rather than assuming OpenAI compatibility. Measure warm prefill and decode separately with fixed prompts, concurrency and hardware; report memory, context and sampling parameters.

## Workflow

1. Confirm the task's expected output, constraints, relevant instructions, and authoritative inputs.
2. Inspect the existing implementation and the closest project examples before choosing a technique.
3. Work in small reversible steps and keep each change tied to a user requirement.
4. Verify the result with the narrowest reliable project check and review all touched files.

## Verification and failure modes

Report observed results and remaining uncertainty. Check edge cases, compatibility, and accidental scope changes. Do not claim a command, tool, device, or external service worked unless its result was observed.
