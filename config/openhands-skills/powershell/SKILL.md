---
name: powershell
description: Use for powershell; Inspect parameter types and object pipelines.
---

Inspect the supported PowerShell edition and whether commands return objects or native text. Use explicit parameter types, literal paths and terminating error handling where needed; check native process exit codes separately. Exercise paths with spaces and clean up temporary state.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
