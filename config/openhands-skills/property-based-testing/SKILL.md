---
name: property-based-testing
description: Use for property based testing; Define an invariant and a generator covering boundary values.
---

State an invariant independent of the implementation and generate both valid and invalid inputs, including empty and extreme cases. Constrain generators to the real domain, inspect shrunk counterexamples, and retain a deterministic regression example for each discovered defect.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
