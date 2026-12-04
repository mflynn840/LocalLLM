---
noteId: be8abda0ed3111f18cc4bf548aaf502a
tags: []
name: mlflow
description: Use for mlflow; Record dataset revision, parameters and artifact signature.
---

Inspect tracking URI, experiment and artifact store configuration without exposing credentials. Log dataset version, resolved parameters, metrics and model signature. Reload an artifact in a clean environment and compare predictions; avoid writing to a remote registry without authorization.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
