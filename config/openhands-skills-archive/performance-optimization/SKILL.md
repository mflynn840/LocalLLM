---
noteId: be8abda3ed3111f18cc4bf548aaf502a
tags: []
name: performance-optimization
description: Use for performance optimization; Profile a representative workload.
---

Measure a representative workload before editing and identify the actual bottleneck using a profiler or counters. Choose a change tied to that evidence, preserve output semantics and compare against the same baseline with repeated measurements. Report variance, memory tradeoffs and workloads that did not improve.

## Workflow

1. Capture a representative workload and a correct output reference. Record latency, throughput, CPU/GPU use, peak memory, hardware, versions, and input dimensions.
2. Profile first to locate the dominant cost; do not optimize a visually suspicious but unmeasured code path.
3. Apply one change at a time and compare the same workload with `openhands-cap benchmark` or the project's benchmark harness. Use profiler tooling for attribution.
4. Run numerical equivalence or quality checks before accepting speed or memory improvements.

## Verification and failure modes

Report warmup, repetitions, median, tail latency, variance, and resource trade-offs. Avoid claims from a single run or unsynchronized GPU timer. Reject optimizations that violate output tolerance or increase end-to-end latency.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
