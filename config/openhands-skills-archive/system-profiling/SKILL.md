---
name: system-profiling
description: Use for system profiling; Record representative workload and system counters.
---

Define a repeatable workload and baseline before collecting data. Measure CPU, memory, disk, network and GPU utilization over the same interval, correlate with latency and inspect the busiest process or stack. Change one bottleneck at a time and remeasure correctness and performance.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
