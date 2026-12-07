---
name: object-detection
description: Use for object detection; Inspect box conventions and label mapping.
---

Trace image preprocessing and box transforms end to end. Confirm xyxy versus xywh, normalized versus pixel coordinates, resize and padding, class IDs and confidence thresholds. Verify IoU matching and NMS using overlapping and empty predictions, and report per-class metrics across confidence thresholds using held-out images.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
