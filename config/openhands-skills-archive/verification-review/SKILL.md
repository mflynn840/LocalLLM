---
noteId: "c87c2bb3ed3011f18cc4bf548aaf502a"
tags: []
name: "verification-review"
description: Use for verification review; "Review changes and select evidence-based tests before reporting completion.".

---

Identify the requested behavior, risk boundaries and acceptance criteria. Inspect the diff and independently trace changed interfaces, callers, persisted data, error handling and resource cleanup. Select checks that exercise observable behavior and realistic failure paths, rather than testing implementation details.

Run relevant checks only within the user's instructions and use disposable fixtures for state-changing cases. Capture exact commands, exit codes and meaningful output, and inspect failures before retrying. Distinguish checks that passed, failed, were skipped or could not be run.

Review the final changes against each acceptance criterion and report concrete defects with locations and consequences. Never infer success from a tool's availability or claim a test ran without evidence.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
