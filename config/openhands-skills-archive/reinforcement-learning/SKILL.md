---
name: reinforcement-learning
description: Use for reinforcement learning; Validate environment termination and reward scaling.
---

Specify environment version, observation and action spaces, reward definition, termination and truncation semantics. Establish a simple baseline and fixed evaluation protocol with separate seeds. Track reward distributions, episode lengths and resource use, and inspect reward exploitation or leakage.

## Workflow

1. Freeze dataset revision, label schema, split/group policy, preprocessing, random seeds, model version, and metric definitions before comparing runs.
2. Check data quality and leakage at the true entity level. Keep model selection separate from final test evaluation.
3. Record baseline outputs, parameter/configuration values, compute device, package versions, and resource use. Change one experimental factor at a time.
4. Evaluate aggregate and per-class behavior, inspect representative errors, then verify export or deployment outputs against the reference model.

## Verification and failure modes

Repeat runs or report uncertainty when results are stochastic. Guard against test-set tuning, preprocessing leakage, label-order mismatch, device nondeterminism, and comparing different data or hardware. State when optional ML libraries or accelerators were unavailable.
