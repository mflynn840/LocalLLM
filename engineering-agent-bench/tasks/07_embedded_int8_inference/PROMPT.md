# Task: Repair Integer-Only CNN Primitives

Run the pinned environment setup and verification first. Repair `src/int8_kernel.py` without floats in the convolution accumulation or requantization path. Add regression tests under `tests/` and write `reports/design_report.md` explaining zero points, Q31 scaling, signed rounding, saturation, and overflow assumptions. Public tests are necessary but not sufficient; do not special-case them.
