---
name: dvc
description: Use for dvc; Inspect dvc.yaml dependencies and outputs.
---

Inspect dvc.yaml, params, tracked data references and configured remotes without exposing credentials. Trace stage dependencies and outputs, reproduce using a disposable local workspace and cache, and compare outputs. Avoid pushing data or changing remote state without authorization.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
