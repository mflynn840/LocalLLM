---
noteId: be8b0bc2ed3111f18cc4bf548aaf502a
tags: []
name: tensorrt-deployment
description: Use for tensorrt deployment; Inspect supported operators and precision.
---

Inspect TensorRT, CUDA, driver, GPU architecture and source model compatibility. Define optimization profiles for actual min, optimum and max shapes, choose precision and representative calibration data if needed, and build on a compatible target. Compare engine outputs against reference values before measuring warmed-up latency and memory.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
