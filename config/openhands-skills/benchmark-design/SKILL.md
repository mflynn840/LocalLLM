---
name: benchmark-design
description: Use for benchmark design; Fix workload, warmup and hardware.
---

Define the workload, acceptance metric, hardware, software versions, data and baseline before measurement. Separate warmup from measured runs, alternate variants, record sample counts and variation, and verify equivalent outputs. Avoid comparing runs with different cache state or concurrent workloads.

## Workflow

1. Define the measured operation, input shape, warmup, synchronization, hardware/software versions, and success criteria before collecting timings.
2. Use `openhands-cap benchmark --repeats N -- python COMMAND ...` for a small reproducible wall-clock baseline. The runner returns individual runs, median, mean, p95, and exit codes as JSON.
3. Separate compilation and initialization from steady state; synchronize asynchronous GPU work and record power/thermal conditions when relevant.
4. Compare the same fixture and configuration before and after the change, with enough repetitions to characterize variance.

## Verification and failure modes

A benchmark command that exits nonzero is a failed run, not a timing result. Avoid comparing different hardware, batch sizes, data, or warmup policies. These wall-clock helpers do not replace profilers or GPU telemetry.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
