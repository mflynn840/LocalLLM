---
name: gpu-profiling
description: Use for gpu profiling; Warm up and synchronize device work.
---

Fix model, inputs, precision and hardware state. Warm up, synchronize asynchronous device work and measure repeated runs. Capture a profiler trace to separate host overhead, transfers and kernels; inspect utilization and memory. Compare correctness and report variability after each targeted change.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
