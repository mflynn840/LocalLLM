---
name: code-review
description: Use for code review; Read the diff against its base.
---

Establish the requested behavior and the exact diff, including staged and unstaged changes when relevant. Read surrounding code and trace changed interfaces through callers, persisted data, configuration and tests. Do not assume a test passing proves the changed path was exercised.

Look for concrete regressions: wrong output, input boundaries, unsafe state transitions, compatibility breaks, concurrency, error handling and resource cleanup. For each candidate, construct a realistic trigger and trace the resulting behavior to evidence in the code. Check whether the issue already existed and whether the change actually introduces it.

Prioritize actionable defects by impact and likelihood. Report each with a precise file and line, trigger, observed consequence and enough context to reproduce. Separate confirmed defects from uncertainty or missing evidence. Avoid proposing broad refactors as findings unless they cause a demonstrable problem.

If the user requested review only, leave files unchanged. State the scope and checks actually performed and identify meaningful gaps; do not invent test results.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
