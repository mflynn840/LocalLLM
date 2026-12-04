---
name: regression-prevention
description: Use for regression prevention; Minimize the production failure into a fixture.
---

Reduce a known failure to a deterministic fixture, identify the observable contract and establish that the fixture exercises the defect. Add coverage at the narrowest meaningful boundary, include relevant adjacent cases and avoid tests coupled solely to internal structure.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
