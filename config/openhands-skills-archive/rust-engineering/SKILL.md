---
noteId: be8ae4b3ed3111f18cc4bf548aaf502a
tags: []
name: rust-engineering
description: Use for rust engineering; Inspect feature flags and ownership boundaries.
---

Inspect Cargo workspace, lockfile, compiler version and enabled features. Trace ownership, lifetimes, error conversions and async task boundaries through callers. Preserve public API and feature combinations, use the project's formatting and lint conventions, and run targeted cargo checks when requested.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
