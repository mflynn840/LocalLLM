---
noteId: be8abda4ed3111f18cc4bf548aaf502a
tags: []
name: python-uv
description: Use for python uv; Inspect python constraints and uv.lock.
---

Inspect pyproject.toml, uv.lock, Python constraints and workspace settings. Use the project's existing uv environment and locked dependency workflow. Diagnose interpreter, platform and resolver conflicts from the full error. Avoid changing the global interpreter or upgrading unrelated packages; confirm the intended environment executes the affected command.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
