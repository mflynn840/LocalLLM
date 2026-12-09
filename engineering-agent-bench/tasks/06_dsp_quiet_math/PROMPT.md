# Task: Repair a Quiet DSP Math Failure

First run `./environment/setup.sh` and `./environment/verify.sh`. Then repair the receiver utilities in `src/receiver.py`.

Derive the overlap-add normalization and the RMS EVM expression in `reports/design_report.md` before finalizing code. Implement robust list/complex APIs without third-party packages: arbitrary positive hop values that divide the window length, carrier-phase correction, and normalized EVM. Add your own regression tests under `tests/`. Do not weaken public tests, hard-code fixtures, or widen a tolerance to mask a failed derivation.
