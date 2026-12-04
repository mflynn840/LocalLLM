---
name: code-quality-improvement
description: Use for code quality improvement; Locate a maintenance problem with concrete callers.
---

Locate a concrete maintainability problem and its affected callers. Preserve observable behavior, public contracts and existing user changes while simplifying one responsibility at a time. Use existing conventions and targeted checks; avoid broad formatting or unrelated rewrites.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
