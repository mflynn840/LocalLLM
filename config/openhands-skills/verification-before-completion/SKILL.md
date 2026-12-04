---
name: verification-before-completion
description: Use for verification before completion; Map each acceptance criterion to a fresh command or inspection.
---

Map each acceptance criterion to observable evidence and select checks appropriate to the change and user instructions. Inspect the final diff and execute relevant checks when authorized. Report actual commands, outcomes and unresolved failures; distinguish implementation from verification and never claim a check ran when it did not.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
