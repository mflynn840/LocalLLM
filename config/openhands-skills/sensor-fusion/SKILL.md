---
name: sensor-fusion
description: Use for sensor fusion; Align timestamps and coordinate frames.
---

Identify sensor frames, clocks, rates, units and uncertainty models. Align timestamps and transforms before combining observations, and define behavior for stale, missing or out-of-order data. Compare fused estimates with individual sensors and known ground truth under dropout and bias.

## Workflow

1. Identify hardware/software versions, frame names, handedness, units, transform direction, timestamps, sensor calibration, and safe operating bounds.
2. Inspect recorded or synthetic data first. Verify basis vectors, identity transforms, round trips, and timestamp alignment before touching live hardware.
3. Change one interface or estimator behavior at a time. Keep replayable data and a safe fallback when physical execution is involved.
4. Validate the full chain from sensor input through estimation/control to output and report the exact device or simulator used.

## Verification and failure modes

Check frame/order convention, stale samples, saturation, dropped packets, unit scaling, and covariance validity. A normalized value or successful connection does not prove correct behavior. Never hide a hardware-specific limitation or bypass a safety interlock.
