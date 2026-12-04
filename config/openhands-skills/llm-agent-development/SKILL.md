---
name: llm-agent-development
description: Use for llm agent development; Trace one request through tool validation and observation.
---

Trace the user request through prompt construction, tool schemas, model response parsing, validation, tool execution and observation. Reproduce failures with recorded sanitized events, distinguish invalid model calls from tool errors, and bound retries. Evaluate task outcomes using independent fixtures and metrics rather than tool-count or startup alone.

## Workflow

1. Confirm the task's expected output, constraints, relevant instructions, and authoritative inputs.
2. Inspect the existing implementation and the closest project examples before choosing a technique.
3. Work in small reversible steps and keep each change tied to a user requirement.
4. Verify the result with the narrowest reliable project check and review all touched files.

## Verification and failure modes

Report observed results and remaining uncertainty. Check edge cases, compatibility, and accidental scope changes. Do not claim a command, tool, device, or external service worked unless its result was observed.
