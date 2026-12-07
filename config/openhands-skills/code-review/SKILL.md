---
name: code-review
description: Use when reviewing a patch; traces changed behavior through callers and reports concrete, reproducible defects.
---

Establish the requested behavior and the exact diff, including staged and unstaged changes when relevant. Read surrounding code and trace changed interfaces through callers, persisted data, configuration and tests. Do not assume a test passing proves the changed path was exercised.

Look for concrete regressions: wrong output, input boundaries, unsafe state transitions, compatibility breaks, concurrency, error handling and resource cleanup. For each candidate, construct a realistic trigger and trace the resulting behavior to evidence in the code. Check whether the issue already existed and whether the change actually introduces it.

Prioritize actionable defects by impact and likelihood. Report each with a precise file and line, trigger, observed consequence and enough context to reproduce. Separate confirmed defects from uncertainty or missing evidence. Avoid proposing broad refactors as findings unless they cause a demonstrable problem.

If the user requested review only, leave files unchanged. State the scope and checks actually performed and identify meaningful gaps; do not invent test results.

