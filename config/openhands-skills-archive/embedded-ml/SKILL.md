---
name: embedded-ml
description: Use for embedded ml; Measure target memory, power and latency budgets.
---

Identify target CPU or accelerator, RAM, storage, power budget, supported runtime and input pipeline. Benchmark a simple baseline on representative recorded inputs, convert or optimize with documented preprocessing and quantization, and compare task quality and latency on the actual device. Preserve a recoverable deployment path.

## Workflow

1. Identify hardware/software versions, frame names, handedness, units, transform direction, timestamps, sensor calibration, and safe operating bounds.
2. Inspect recorded or synthetic data first. Verify basis vectors, identity transforms, round trips, and timestamp alignment before touching live hardware.
3. Change one interface or estimator behavior at a time. Keep replayable data and a safe fallback when physical execution is involved.
4. Validate the full chain from sensor input through estimation/control to output and report the exact device or simulator used.

## Verification and failure modes

Check frame/order convention, stale samples, saturation, dropped packets, unit scaling, and covariance validity. A normalized value or successful connection does not prove correct behavior. Never hide a hardware-specific limitation or bypass a safety interlock.
