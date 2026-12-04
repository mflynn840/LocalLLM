---
name: pytest
description: Use for pytest; Inspect collection and fixture scope.
---

Inspect pytest configuration, collection paths, marks and fixture scopes. Run the failing node or relevant subset with the project's interpreter, examine setup and teardown as well as assertions, and reproduce ordering issues with isolated runs. Use temporary paths and deterministic fixtures; report exact commands and skips.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
