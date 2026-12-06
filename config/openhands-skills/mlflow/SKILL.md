---
noteId: be8abda0ed3111f18cc4bf548aaf502a
tags: []
name: mlflow
description: Use for mlflow; Record dataset revision, parameters and artifact signature.
---

Use the `mlflow` MCP tools to inspect the configured tracking URI, experiments, runs, metrics, artifacts, and model registry. Never expose credentials. Log dataset version, parameters, metrics and model signature. Reload an artifact in a clean environment and compare predictions; ask before changing or deleting data in a remote tracking store or registry.

## Workflow

1. Call `health` and `get_experiments` to confirm the tracking store and find the relevant experiment. Use `get_experiment_by_name` when the user gives a name.
2. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
3. Use `query_runs`, `get_runs`, `get_run`, `get_run_metric`, and `compare_runs` to inspect a small, relevant set of runs. Check data quality and leakage at the true entity level, and keep model selection separate from final test evaluation.
4. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
5. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model. Before registry writes, confirm the target name, version, alias, and tracking server with the user.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
