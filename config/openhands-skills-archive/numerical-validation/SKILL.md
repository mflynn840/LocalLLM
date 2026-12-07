---
name: numerical-validation
description: Use for numerical validation; Use a trusted higher-precision reference.
---

Define expected units, range and tolerance using an independent reference or analytic case. Check absolute error near zero and relative error at scale, plus NaNs, infinities, shape and dtype. Test extreme and degenerate inputs and explain any tolerance choice.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
