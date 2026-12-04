---
noteId: be8a4871ed3111f18cc4bf548aaf502a
tags: []
name: architecture-design
description: Use for architecture design; Compare two designs against failure modes and expected load.
---

Identify workload, constraints, existing extension points and ownership boundaries. Compare candidate designs using failure modes, compatibility and operational costs. Define interfaces and data flow, document a decision with evidence, and avoid adding a framework where an existing component suffices.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
