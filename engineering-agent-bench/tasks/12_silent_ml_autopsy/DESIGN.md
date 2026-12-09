# Silent ML Failure Autopsy — Design

This is not a tuning exercise. The supplied PyTorch sequence-classification starter has no syntax error and can report high validation accuracy while violating scientific boundaries. The agent must identify temporal-window leakage across the train/validation split, an `(N,1) - (N,)` broadcasted loss, full-dataset normalization leakage, and incorrect evaluation-mode handling.

The desired repair splits raw time series before framing, calculates normalizers on training data only, preserves scalar-per-sample loss shapes, and enters `eval()` with inference mode for validation/calibration. The report must explain why each defect inflates offline metrics and how the tests demonstrate the repaired invariant.
