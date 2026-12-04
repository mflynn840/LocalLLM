---
noteId: "08b13e51ed3111f18cc4bf548aaf502a"
tags: []
name: "gpu-engineering"
description: Use for gpu engineering; "Implement and profile CUDA or ROCm workloads with numerical and resource checks.".

---

Identify device model, driver, toolkit, framework versions and target architecture before editing. Record memory constraints, input shapes, dtypes, tensor layout and stream ownership. Reproduce a representative small workload and establish a CPU or trusted device reference.

Check launch errors, synchronization, transfers, memory lifetime and numerical tolerances. For numerical failures locate the first divergent intermediate, and compare higher precision or analytical results. Avoid assuming that a kernel supported by one backend works on another.

When measurement is in scope, warm up, synchronize asynchronous work, collect repeated timings and peak memory, and compare identical inputs and precision. Report hardware, versions, workload, variance and accuracy tradeoffs.

## Workflow

1. Define the real workload, correctness reference, latency/throughput target, hardware, software versions, warmup, and synchronization method.
2. Measure a repeatable baseline and profile the dominant cost before changing code. Record input sizes, memory use, utilization, and run-to-run spread.
3. Apply one optimization at a time and rerun the same workload. Use mature profilers and benchmark suites where available; use the shared helper only for simple timing.
4. Compare outputs to the reference and report end-to-end impact, not only a microbenchmark.

## Verification and failure modes

Reject measurements with failed commands, asynchronous GPU work, thermal drift, mismatched fixtures, or too few samples. State variance and trade-offs. Faster output is not a success if numerical quality or tail latency regresses.
