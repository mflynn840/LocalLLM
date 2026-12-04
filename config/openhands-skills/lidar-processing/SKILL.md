---
name: lidar-processing
description: Use for lidar processing; Inspect point fields, frames and units.
---

Inspect sensor model, point fields, timestamp, units and coordinate frame. Replay a recorded cloud, verify transformations and synchronization, then apply filtering while tracking point counts and spatial bounds. Validate against known geometry and check empty, sparse and out-of-range returns.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
