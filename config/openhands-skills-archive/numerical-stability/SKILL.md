---
name: numerical-stability
description: Use for numerical stability; Locate the first nonfinite intermediate.
---

Locate the first nonfinite or divergent intermediate with a small input. Inspect scale, dtype, condition number, divisions and cancellation, and compare with a higher-precision or analytical reference. Use stable formulations and justified tolerances; check gradients and edge cases after the change.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
