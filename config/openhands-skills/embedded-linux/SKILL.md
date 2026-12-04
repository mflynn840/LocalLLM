---
name: embedded-linux
description: Use for embedded linux; Identify kernel, device tree and userspace ABI.
---

Identify board, kernel, device tree, bootloader and userspace versions. Inspect device permissions, logs and configuration from the target before making changes. Reproduce with a minimal command or fixture, preserve a recovery path, and verify behavior on actual hardware when available.

## Workflow

1. Identify hardware/software versions, frame names, handedness, units, transform direction, timestamps, sensor calibration, and safe operating bounds.
2. Inspect recorded or synthetic data first. Verify basis vectors, identity transforms, round trips, and timestamp alignment before touching live hardware.
3. Change one interface or estimator behavior at a time. Keep replayable data and a safe fallback when physical execution is involved.
4. Validate the full chain from sensor input through estimation/control to output and report the exact device or simulator used.

## Verification and failure modes

Check frame/order convention, stale samples, saturation, dropped packets, unit scaling, and covariance validity. A normalized value or successful connection does not prove correct behavior. Never hide a hardware-specific limitation or bypass a safety interlock.
