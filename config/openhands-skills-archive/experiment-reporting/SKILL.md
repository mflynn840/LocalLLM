---
noteId: be8a9692ed3111f18cc4bf548aaf502a
tags: []
name: experiment-reporting
description: Use for experiment reporting; Record hypothesis, configuration and dataset.
---

Record hypothesis, data provenance, split, configuration, code revision, environment and baseline. Present primary metrics with sample counts and uncertainty, include failure cases and resource use, and distinguish exploratory findings from prespecified results. Provide enough detail to reproduce the run.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
