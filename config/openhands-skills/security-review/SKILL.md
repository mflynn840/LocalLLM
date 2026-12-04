---
noteId: 08b16561ed3111f18cc4bf548aaf502a
tags: []
name: security-review
description: Use for security review; Review code changes for realistic security boundaries and exploitable defects.
---

Map assets, entry points, trust boundaries and current permissions. Trace untrusted input to file, process, network, database and authentication operations. Establish a concrete trigger and consequence for each finding, use isolated evidence, and propose a proportional fix with its compatibility impact.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
