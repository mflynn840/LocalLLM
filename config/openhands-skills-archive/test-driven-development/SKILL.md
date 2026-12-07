---
noteId: be8b0bc4ed3111f18cc4bf548aaf502a
tags: []
name: test-driven-development
description: Use for test driven development; Capture one missing behavior in a small test.
---

Identify one observable behavior and write a focused deterministic test with independently derived expectations. When the user's workflow allows testing, run it to establish the intended failure, implement the smallest change and rerun. Refactor with behavior preserved, and respect explicit instructions to defer tests. Read references/writing-good-tests.md when selecting assertions or test doubles.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
