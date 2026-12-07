---
name: systematic-debugging
description: Use when diagnosing a reproducible software failure; gathers evidence, tests causes, and verifies a minimal fix.
---

Reproduce the failure and capture the full error and environment. Trace to the first incorrect state, formulate a falsifiable hypothesis and run a minimal experiment. Correct the cause, verify the original case and adjacent behavior when testing is in scope, and report unresolved uncertainty.

## Workflow

1. Reproduce the reported behavior with the smallest safe input and preserve the first complete error, command, versions, and relevant log window.
2. Inspect environment availability with `openhands-cap environment PACKAGE...` and bounded logs with `openhands-cap logs PATH`; never print environment variable values or credentials.
3. Trace the first incorrect state backward through the caller and data boundary. Write one falsifiable hypothesis and choose an experiment that distinguishes it from alternatives.
4. Fix the cause, add a regression case when appropriate, rerun the original reproduction, then inspect adjacent behavior.

## Verification and failure modes

A later stack trace can obscure the first cause; start from the earliest relevant error. Do not edit logs, remove the failing test, or claim success from process startup alone. Record when a reproduction is nondeterministic or hardware-dependent.

See [capability-tools.md](../repository-exploration/references/capability-tools.md) for deterministic diagnostic commands.

