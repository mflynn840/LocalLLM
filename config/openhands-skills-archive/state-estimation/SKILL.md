---
noteId: be8ae4b8ed3111f18cc4bf548aaf502a
tags: []
name: state-estimation
description: Use for state estimation; Define state, dynamics and observation units.
---

Define state vector, coordinate frames, units, process model and observation assumptions. Align timestamps and account for sensor uncertainty, bias and missing measurements. Evaluate estimated trajectories and residuals against known reference data or simulation and report uncertainty.

## Workflow

1. Record state ordering, units, frame, timestamp, process/measurement models, and covariance convention.
2. Test prediction and update with an identity case, a known constant-velocity trajectory, and a deliberately inconsistent measurement.
3. Check covariance shape, symmetry, finite values, and positive semidefiniteness after each update. Compare innovations and normalized residuals to expected bounds.
4. Plot estimate, ground truth, residuals, and uncertainty over synchronized data using the project's visualization tools.

## Verification and failure modes

A plausible trajectory can hide a wrong frame, timestamp offset, or overconfident covariance. Preserve units and frame IDs through every transform and check numerical stability near singular geometry.

