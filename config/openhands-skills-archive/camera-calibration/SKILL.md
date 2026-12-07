---
noteId: be8a6f81ed3111f18cc4bf548aaf502a
tags: []
name: camera-calibration
description: Use for camera calibration; Inspect checkerboard coverage and image dimensions.
---

Record camera model, resolution, lens and calibration pattern dimensions. Capture views spanning the image with varied orientation and avoid motion blur. Fit intrinsics using suitable distortion assumptions, inspect per-view reprojection errors and residual patterns, then validate on held-out images and save resolution-specific parameters.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
