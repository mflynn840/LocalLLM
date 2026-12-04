---
name: docker-engineering
description: Use for docker engineering; Inspect resolved Compose settings and image architecture.
---

Inspect the resolved Compose service, Dockerfile, image architecture, user, mounts, environment names and network boundaries without printing secrets. Reproduce in a disposable container and distinguish build-time from runtime failures. Preserve named volumes and user data, check bind mount ownership, and verify health and logs after changes.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
