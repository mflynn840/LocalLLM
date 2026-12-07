---
noteId: be8b0bc5ed3111f18cc4bf548aaf502a
tags: []
name: visual-verification
description: Use for visual verification; Render at specified viewport sizes.
---

Identify target viewport, browser and representative content. Inspect the rendered page at relevant widths and zoom, including empty, long text and error states. Compare screenshots with the requested design and check clipping, focus, responsive behavior and contrast.

## Workflow

1. Convert the acceptance criteria into observable assertions and identify deterministic fixtures and cleanup requirements.
2. Reproduce the current behavior before editing. Choose unit tests for isolated logic, integration tests for boundaries, and end-to-end tests only for real user paths.
3. Exercise success, invalid input, boundary values, error propagation, and resource cleanup. Keep timing and randomness controlled when possible.
4. Run the narrow suite, inspect failures completely, and then run the project’s relevant broader suite.

## Verification and failure modes

Confirm the test actually fails when the behavior is broken and passes for the intended fix. Avoid mocks that reproduce the implementation instead of the contract, order-dependent fixtures, swallowed exceptions, and green summaries that hide skipped tests.
