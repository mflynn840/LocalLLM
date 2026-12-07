---
name: "gpu-engineering"
description: Use when profiling CUDA or ROCm workloads; compares correctness, latency, memory, and hardware limits.
---

Identify device model, driver, toolkit, framework versions and target architecture before editing. Record memory constraints, input shapes, dtypes, tensor layout and stream ownership. Reproduce a representative small workload and establish a CPU or trusted device reference.

Check launch errors, synchronization, transfers, memory lifetime and numerical tolerances. For numerical failures locate the first divergent intermediate, and compare higher precision or analytical results. Avoid assuming that a kernel supported by one backend works on another.

When measurement is in scope, warm up, synchronize asynchronous work, collect repeated timings and peak memory, and compare identical inputs and precision. Report hardware, versions, workload, variance and accuracy tradeoffs.

