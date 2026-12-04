---
name: visualization-design
description: Use for visualization design; Choose the comparison the reader needs.
---

Identify the reader's comparison and data units, then choose an encoding that makes the relevant difference visible. Verify aggregations and uncertainty against source data, use legible labels and accessible colors, and inspect the rendered output at its intended size.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
