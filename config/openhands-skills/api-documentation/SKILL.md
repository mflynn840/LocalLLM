---
noteId: be8a4870ed3111f18cc4bf548aaf502a
tags: []
name: api-documentation
description: Use for api documentation; Derive examples from actual schemas.
---

Read the actual schema and implementation for supported versions, authentication and error behavior. Describe inputs, outputs, status codes and pagination with runnable examples that avoid real secrets. Verify examples against a local fixture or implementation when allowed, and clearly mark version-specific behavior.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
