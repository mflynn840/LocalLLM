---
name: image-segmentation
description: Use for image segmentation; Check mask IDs and nearest-neighbor label resizing.
---

Inspect mask encoding, class-to-index mapping, ignore labels and image alignment. Resize labels with nearest-neighbor interpolation and confirm augmentation uses identical geometry for images and masks. Verify logits and target shapes and calculate per-class IoU or Dice, including absent classes and ignored pixels.

## Workflow

1. Record image encoding, color order, bit depth, orientation, dimensions, camera model, coordinate origin, units, and transform direction.
2. Trace every resize, crop, padding, distortion correction, and frame conversion; preserve the exact inverse mapping needed by downstream labels.
3. Validate with synthetic geometry and representative real samples, including border cases and empty or invalid detections. Compare numeric metrics and rendered images.
4. Check calibration or annotations against independent observations before changing thresholds or model settings.

## Verification and failure modes

Test RGB/BGR order, inclusive/exclusive box edges, aspect ratio, distortion assumptions, and resolution-specific calibration. Visual plausibility alone can conceal systematic coordinate errors; report held-out errors and rejected inputs.
