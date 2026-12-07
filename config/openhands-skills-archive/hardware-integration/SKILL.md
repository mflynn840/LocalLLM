---
name: hardware-integration
description: Use for hardware integration; Confirm pinout, voltage and protocol from device documentation.
---

Identify the exact device revision, pinout, voltage levels, protocol and power requirements from primary documentation. Confirm common ground, electrical limits and bus ownership before connecting or issuing commands. Start with safe read-only identification, log observations and preserve a recovery path.

## Workflow

1. Identify hardware/software versions, frame names, handedness, units, transform direction, timestamps, sensor calibration, and safe operating bounds.
2. Inspect recorded or synthetic data first. Verify basis vectors, identity transforms, round trips, and timestamp alignment before touching live hardware.
3. Change one interface or estimator behavior at a time. Keep replayable data and a safe fallback when physical execution is involved.
4. Validate the full chain from sensor input through estimation/control to output and report the exact device or simulator used.

## Verification and failure modes

Check frame/order convention, stale samples, saturation, dropped packets, unit scaling, and covariance validity. A normalized value or successful connection does not prove correct behavior. Never hide a hardware-specific limitation or bypass a safety interlock.
