---
name: test-failure-analysis
description: Use for test failure analysis; Run the exact failing node in isolation.
---

Run the exact failing case with the same environment and capture the complete error. Determine whether failure is collection, setup, assertion or teardown. Inspect fixture scope and ordering, reduce the input, and form a falsifiable hypothesis before changing code.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
