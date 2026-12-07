---
name: stereo-vision
description: Use for stereo vision; Validate synchronization and rectification.
---

Verify camera synchronization, calibration, image resolution and coordinate conventions. Rectify both views, inspect epipolar alignment, and derive disparity and depth with documented units and baseline. Validate distances on known targets and handle invalid disparities, occlusions and low-texture regions explicitly.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
