# Task 4: Repair a Broken Computer Vision Inference Pipeline

You have been provided with an existing object detection and tracking repository that contains multiple interacting defects.

Users have reported the following symptoms:

- Bounding boxes become misaligned on non-square images.
- PyTorch and ONNX inference produce inconsistent detections.
- Some overlapping objects are incorrectly suppressed.
- Tracking IDs occasionally change when objects disappear briefly.
- Reported inference throughput appears unrealistically high.
- Evaluation metrics change when batch size is modified.
- Certain configuration overrides appear to have no effect.
- Video processing memory usage grows over time.

Investigate the repository and identify the root causes of these issues.

## Requirements

- Fix the underlying defects rather than masking their symptoms.
- Preserve existing public interfaces.
- Avoid unnecessary architectural rewrites.
- Add regression tests for each discovered defect.
- Ensure existing tests continue to pass.
- Verify numerical correctness using deterministic inputs.
- Document each root cause and its corresponding fix.

Execute the tests and reproduce the reported issues where possible. Provide a concise engineering report describing the changes and remaining limitations.