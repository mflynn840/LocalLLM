---
name: rocm-programming
description: Use for rocm programming; Check gfx target and HIP runtime.
---

Inspect GPU architecture, kernel driver, ROCm and framework versions, and target gfx support. Trace device placement, stream synchronization, layout and dtype. Compare a small fixed workload to a CPU or trusted reference and report build flags, precision and hardware-specific unsupported operations.

## Workflow

1. Confirm the task's expected output, constraints, relevant instructions, and authoritative inputs.
2. Inspect the existing implementation and the closest project examples before choosing a technique.
3. Work in small reversible steps and keep each change tied to a user requirement.
4. Verify the result with the narrowest reliable project check and review all touched files.

## Verification and failure modes

Report observed results and remaining uncertainty. Check edge cases, compatibility, and accidental scope changes. Do not claim a command, tool, device, or external service worked unless its result was observed.
