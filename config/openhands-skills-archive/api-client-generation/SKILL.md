---
name: api-client-generation
description: Use for api client generation; Generate from the versioned schema.
---

Identify the source API specification, generator version, target language and compatibility requirements. Generate in a disposable directory, inspect authentication, serialization, error and pagination behavior, and integrate using existing project conventions. Compare generated calls against the actual API contract and avoid overwriting handwritten code.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
