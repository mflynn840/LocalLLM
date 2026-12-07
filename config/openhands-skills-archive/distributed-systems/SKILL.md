---
noteId: be8a6f89ed3111f18cc4bf548aaf502a
tags: []
name: distributed-systems
description: Use for distributed systems; Map failure domains and consistency assumptions.
---

Identify consistency requirements, failure domains, ownership and communication boundaries. Trace requests through timeouts, retries, duplicate delivery and partial failure. Define idempotency and recovery behavior, then reproduce with isolated fault injection and inspect state after restart.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
