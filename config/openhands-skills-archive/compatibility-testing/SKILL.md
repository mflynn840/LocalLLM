---
noteId: be8a6f83ed3111f18cc4bf548aaf502a
tags: []
name: compatibility-testing
description: Use for compatibility testing; Construct a matrix of supported versions and persisted formats.
---

Build a matrix of supported versions, platforms, data formats and upgrade directions. Exercise the oldest supported persisted data and public clients against the changed component. Check fallback and error messages when a combination is unsupported, and document untested cells.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
