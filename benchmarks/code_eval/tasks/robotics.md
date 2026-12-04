---
noteId: "f6fe64c0ed3611f18cc4bf548aaf502a"
tags: []

---

Implement `robotics.py` using NumPy for differential-drive localization. Expose `motion(state, left, right, wheel_base)`, returning [x, y, heading] after wheel travel distances left and right; use the exact constant-curvature model, including the straight-line limit and heading normalized to [-pi, pi). Expose `motion_jacobian(state, left, right, wheel_base)` as the analytic 3x3 derivative with respect to state. Expose `run(seed)` returning a dict of NumPy arrays `truth`, `dead_reckoning`, `ekf` (each N x 3), and `covariances` (N x 3 x 3). Simulate a reproducible trajectory with straight segments, turns, acceleration and stopping, noisy wheel encoders, IMU bias and noise, intermittent noisy position observations and dropout. Implement a real EKF, including an IMU measurement update, and compare to dead reckoning. Across seeds 11, 29, 47, target at least 30% lower aggregate position RMSE than dead reckoning. Provide derivations, tests, reproducible evaluation and trajectory, uncertainty, error and sensor visualizations. Run the evaluation.
