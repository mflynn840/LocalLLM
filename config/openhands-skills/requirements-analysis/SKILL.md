---
name: requirements-analysis
description: Use for requirements analysis; Convert examples into observable acceptance criteria.
---

Extract the requested outcome, constraints, interfaces and acceptance criteria from the user and repository. Separate explicit requirements from assumptions, identify compatibility and state-preservation boundaries, and resolve contradictions from existing evidence. Use examples to make ambiguous behavior observable.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
