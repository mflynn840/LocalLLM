---
name: release-engineering
description: Use for release engineering; Inspect release metadata and changelog.
---

Inspect versioning, changelog, build and release pipeline. Build from a known revision, validate installation and artifact contents in an isolated environment, and verify provenance. Prepare release notes and rollback steps; publish or tag only with task-specific authorization.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
