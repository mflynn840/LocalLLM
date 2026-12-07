---
name: root-cause-analysis
description: Use for root cause analysis; Bisect a reproducible input or revision.
---

Reproduce the symptom, collect the complete error and trace the causal path to the first incorrect state. Form a falsifiable hypothesis, isolate one variable at a time and verify a minimal experiment. Fix the underlying cause and document supporting evidence and remaining alternatives.

## Workflow

1. Confirm the task's expected output, constraints, relevant instructions, and authoritative inputs.
2. Inspect the existing implementation and the closest project examples before choosing a technique.
3. Work in small reversible steps and keep each change tied to a user requirement.
4. Verify the result with the narrowest reliable project check and review all touched files.

## Verification and failure modes

Report observed results and remaining uncertainty. Check edge cases, compatibility, and accidental scope changes. Do not claim a command, tool, device, or external service worked unless its result was observed.
