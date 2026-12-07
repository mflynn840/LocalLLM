---
name: architecture-documentation
description: Use for architecture documentation; Trace runtime boundaries and data ownership.
---

Identify the intended audience and system boundary. Trace major components, data flows, ownership and deployment dependencies from actual configuration and code. Keep diagrams consistent with interfaces, record important decisions and failure modes, and link claims to source locations.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
