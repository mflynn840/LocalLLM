---
name: nodejs-development
description: Use for nodejs development; Inspect engines, lockfile and module format.
---

Inspect Node version, package manager, lockfile and ESM/CommonJS settings. Trace environment configuration, process lifetimes, streams and asynchronous error handling. Reproduce with the locked dependencies and verify shutdown, exit codes and temporary resource cleanup without exposing secrets.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
