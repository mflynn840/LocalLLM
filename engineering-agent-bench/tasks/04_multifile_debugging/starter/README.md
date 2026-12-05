# Edge inference repair starter

This small, dependency-free Python repository models the geometry, preprocessing, postprocessing, tracking, timing, metric, configuration, and frame-retention boundaries of an object-detection pipeline. Predictions are synthetic so every regression is deterministic and no model weights or accelerator are required.

The contents of this directory are copied to the agent workspace root. Run the baseline suite there:

```sh
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

The starter intentionally contains interacting defects. Preserve the documented function signatures, repair the underlying behavior, add regression coverage in `tests/`, and report the actual before/after results. Do not add or download model weights.
