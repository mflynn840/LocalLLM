# Manifold ES-EKF — Design

The benchmark focuses on error-state invariants that Euler-angle and additive-quaternion implementations often miss. The starter is a dependency-free kernel for a 6-axis IMU filter with delayed pose updates: `exp_so3`, manifold retraction (`boxplus`), the reset Jacobian, and NIS.

The nominal attitude remains on SO(3); perturbations are three-vectors in its tangent space. After injecting an attitude correction, the covariance must receive the reset Jacobian. Delayed updates should be replayed from their measurement timestamp in a full filter, rather than applied at arrival time. The report must outline that replay buffer and specify NEES/NIS chi-squared bounds for a simulation.

Hidden black-box checks use angles and innovations not exposed publicly. They reject naive matrix addition, a missing half-angle reset term, and an innovation statistic that ignores covariance coupling.
