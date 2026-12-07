---
name: python-asyncio
description: Use for python asyncio; Trace task ownership across awaits.
---

Trace the entry point and determine which event loop owns each task, client, lock, and background worker. Find every `create_task`, `gather`, `TaskGroup`, timeout, and shutdown path touching the behavior. Avoid calling `asyncio.run()` from a running loop or sharing loop-bound objects across loops.

For a hang, capture task stacks and identify the awaited operation before changing timeouts. Check whether blocking filesystem, CPU, or synchronous network calls run on the event loop. Move appropriate blocking I/O to a thread, preserving cancellation and thread-safety assumptions.

For cancellation, identify who owns each task and resource. Use `try/finally` or an async context manager for cleanup, allow `CancelledError` to propagate after cleanup, and explicitly await owned tasks at shutdown. Do not blindly retry cancelled operations. For concurrent work, choose bounded concurrency and specify whether one failure should cancel siblings.

When verification is in scope, reproduce the failure with controlled events instead of sleeps, cancel during an await, and assert cleanup and absence of orphan tasks. Report the Python version because `TaskGroup` and cancellation behavior vary by version.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
