---
name: data-pipeline-engineering
description: Use for data pipeline engineering; Trace schema and row counts between stages.
---

Map sources, schemas, keys, transformations and destinations. Track row counts and data quality at each boundary, define idempotency and retry behavior, and handle late or malformed records explicitly. Reproduce a partition in isolation and compare output hashes or independently computed aggregates.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
