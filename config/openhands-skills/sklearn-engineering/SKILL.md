---
noteId: be8ae4b5ed3111f18cc4bf548aaf502a
tags: []
name: sklearn-engineering
description: Use for sklearn engineering; Put preprocessing inside a Pipeline.
---

Inspect input schema, target, split strategy and estimator API. Put learned preprocessing inside a Pipeline fitted only on training folds to prevent leakage. Establish a simple baseline, evaluate on held-out data with appropriate metrics, and persist the fitted pipeline with version information.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
