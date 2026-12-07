---
noteId: be8abda7ed3111f18cc4bf548aaf502a
tags: []
name: regression-testing
description: Use for regression testing; Reproduce a known failure on the old revision.
---

Reproduce the reported failure against the affected revision or an equivalent fixture. Assert the intended observable behavior rather than a specific implementation. Show the fixture exercises the defect, preserve it with the relevant test suite, and check adjacent boundaries.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
