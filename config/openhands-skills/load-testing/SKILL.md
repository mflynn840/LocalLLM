---
name: load-testing
description: Use for load testing; Increase concurrency in bounded steps on a disposable service.
---

Define throughput, error and latency objectives plus a safe resource budget. Use disposable infrastructure and representative traffic, warm up, then increase concurrency in controlled steps. Record percentiles, saturation and recovery, and correlate failures with CPU, memory, network and dependency limits.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
