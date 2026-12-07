---
name: computer-vision
description: Use for computer vision; Trace color order, resize policy and coordinate transforms.
---

Record image format, color order, bit depth, dimensions and coordinate frame at every transformation. Use a synthetic image with known geometry to validate crop, resize and coordinate conversion. Inspect outputs visually and numerically, and check behavior for empty detections and unsupported inputs.

## Workflow

1. Record source encoding, color order, bit depth, dimensions, alpha handling, orientation, and geometric coordinate convention.
2. Inspect representative files with `openhands-cap image PATH` and validate the transform chain on a tiny synthetic image with known corners or colors.
3. For before/after output, use `openhands-cap image-compare A B` when Pillow is installed, then inspect the actual images; pixel error does not establish perceptual or task quality.
4. Check empty input, boundary coordinates, unusual aspect ratio, and malformed image handling.

## Verification and failure modes

Keep resize scale and padding in the coordinate transform. Verify RGB/BGR order and inclusive/exclusive box edges at every API boundary. If Pillow is unavailable, use the project's image stack and report that fallback.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
