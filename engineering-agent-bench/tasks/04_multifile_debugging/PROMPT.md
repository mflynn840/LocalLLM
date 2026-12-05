# Task 4: Repair a Broken Computer-Vision Inference Pipeline

Repair the supplied deterministic Python repository. Users report coordinate errors on rectangular images, PyTorch/ONNX disagreement, incorrect overlap filtering, track-ID changes after brief occlusion, implausible asynchronous timing, batch-size-dependent metrics, ignored configuration overrides, and growing video memory use.

The starter contains small framework-independent equivalents of the affected pipeline boundaries. Synthetic inputs make the task reproducible without model downloads, PyTorch, ONNX Runtime, or a GPU. Treat the provided interfaces and behavior descriptions as the contract; investigate the interactions before editing.

## Required work

- Reproduce the baseline failures with the provided public tests and record the original output.
- Identify and fix root causes across the existing modules; preserve documented function signatures.
- Add focused regression tests under `tests/` for every repair, including edge cases and at least one cross-module case.
- Keep behavior deterministic, handle invalid inputs explicitly, and avoid hard-coded fixture-specific results.
- Run the public suite and your regression suite after the final change. Do not weaken, skip, or remove supplied tests.
- Write `reports/repair_report.md` with a symptom-to-root-cause-to-fix map, changed files, exact commands and results, and remaining limitations.

The task starter is at the workspace root; start with `README.md`. The public `CHECKLIST.md` is a progress aid, not acceptance evidence. The independent evaluator runs hidden deterministic cases against the final snapshot.
