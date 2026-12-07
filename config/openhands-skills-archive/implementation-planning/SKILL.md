---
noteId: be8a9694ed3111f18cc4bf548aaf502a
tags: []
name: implementation-planning
description: Use for implementation planning; Order changes by dependency.
---

Inspect affected interfaces, callers, data formats and tests before dividing work. Order steps by dependency and identify the smallest integration path. Tie each step to observable acceptance criteria, identify risky migrations and rollback needs, and update the plan when evidence changes.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
