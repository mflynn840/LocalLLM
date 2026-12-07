---
noteId: "c87c2bb0ed3011f18cc4bf548aaf502a"
tags: []
name: "ml-experiment"
description: Use for ml experiment; "Design, implement and evaluate reproducible machine learning experiments.".

---

Define the task, baseline, primary metric, data provenance and resource budget before training. Inspect labels, shapes and missing data, and split by entity or time where required to prevent leakage. Fit learned preprocessing on training data only and reserve the test set for a frozen final evaluation.

Record code revision, dependencies, seeds, resolved configuration, dataset hashes and hardware. Validate one small batch, including loss, gradient flow and finite values, before a longer run. Compare against a simple baseline with the same data and evaluation protocol.

Report sample counts, subgroup failures, uncertainty and resource use. Distinguish exploratory changes from prespecified comparisons and preserve sufficient artifacts to reproduce the results.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
