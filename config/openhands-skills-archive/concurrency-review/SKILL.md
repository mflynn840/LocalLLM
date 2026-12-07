---
name: concurrency-review
description: Use for concurrency review; Map shared state and lock ordering.
---

Map shared mutable state, task and process lifetimes, lock order and cancellation points. Trace at least one competing interleaving for each critical update. Check atomicity, deadlocks, starvation and partial failure, then use deterministic barriers or controlled fault injection when validation is in scope.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
