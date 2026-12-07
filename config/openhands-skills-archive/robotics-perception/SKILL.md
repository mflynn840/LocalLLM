---
noteId: be8ae4b2ed3111f18cc4bf548aaf502a
tags: []
name: robotics-perception
description: Use for robotics perception; Replay recorded sensor inputs with known annotations.
---

Identify sensor calibration, frame conventions, timestamps and required output. Replay representative recorded data with annotations, trace transformations and synchronization, and evaluate failure cases such as occlusion and sensor dropout. Compare against ground truth where available and report latency.

## Workflow

1. Write down frame names, handedness, units, transform direction, timestamp source, and sensor calibration revision.
2. Verify rotations with known basis vectors and a synthetic pose. `openhands-cap quaternion X Y Z W` normalizes xyzw quaternions and reports roll-pitch-yaw as a diagnostic.
3. Check transform composition and inversion with identity and round-trip tests; validate covariances for shape, symmetry, and positive semidefiniteness using the project's numeric library.
4. Compare synchronized sensor observations against a known target or recorded bag before modifying the live pipeline.

## Verification and failure modes

Never assume quaternion ordering or frame convention from variable names. Confirm ROS message definitions and timestamps. A normalized quaternion does not validate coordinate frame semantics or calibration quality.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
