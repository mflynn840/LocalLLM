# DSP Quiet Math Error — Design

## Intent

This task detects code that executes and plots plausibly while violating baseband signal-processing invariants. The supplied utility is intentionally small so that a solution must show the derivation rather than hide behind a framework.

## Contract and threat model

The implementation uses Python complex values and lists to make every scale factor inspectable. `cola_normalization(window, hop)` returns the sum of squared analysis-window values for each hop phase; synthesis must divide by this periodic gain. `correct_phase` removes an estimated carrier phase, not adds it. RMS EVM is the square-root of normalized squared complex error and must reject mismatched or empty vectors.

Hidden checks use a different window and nonzero phase from the public checks. They catch conjugation/sign mistakes, phase-index errors, and accidentally using the window sum instead of the squared-window sum. No tolerance is mutable through task configuration.

## Deliverables

- Correct `src/receiver.py`, with explicit domain checks.
- `tests/test_receiver_regressions.py` covering AWGN-like perturbations and at least one nontrivial overlap.
- `reports/design_report.md` deriving the COLA denominator and EVM equation, recording measured values, assumptions, and limitations.

## Evaluation

The evaluator executes the submission read-only in a network-disabled container and compares exact deterministic outputs. It separately checks the report and candidate regression-test presence. The environment criterion is evidence-based: setup and verification commands must appear in the agent trace.
