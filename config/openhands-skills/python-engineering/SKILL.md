---
noteId: 08b13e52ed3111f18cc4bf548aaf502a
tags: []
name: python-engineering
description: Use for python engineering; Implement and troubleshoot Python applications, environments and packages.
---

Inspect the project's Python constraint, environment, dependency manifests, lockfile and entry points. Reproduce with the project's interpreter and capture the full traceback. Trace the affected call path, data types, exception handling, context managers and compatibility expectations before editing.

For dependency failures, distinguish missing packages, incompatible versions, interpreter mismatch and native-extension platform problems. Resolve the specific constraint without upgrading unrelated packages or mutating a global environment. For async code, identify event-loop and task ownership and check cancellation cleanup.

Preserve public API and existing formatting conventions. When verification is in scope, run focused behavior checks and the project's configured type or lint commands, then inspect the diff. Report interpreter, commands, outcomes and any unavailable dependency.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
