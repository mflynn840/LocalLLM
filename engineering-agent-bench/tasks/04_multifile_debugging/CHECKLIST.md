# Computer-vision pipeline repair checklist

## Environment setup (complete before implementation)

- [ ] Read `environment/README.md` and inspect the base image and dependency locks.
- [ ] Finish the project Dockerfile, setup script, and verification script for the task's actual tools and target architecture.
- [ ] Run `./environment/setup.sh` and `./environment/verify.sh`; retain their measured `reports/environment_setup.json` output.
- [ ] Add ignore rules for generated environments, caches, datasets, checkpoints, model binaries, and other large artifacts.


Check an item only after reproducing or verifying it. Preserve the existing public APIs and explain any compatibility change. This checklist intentionally describes user-visible symptoms and engineering practice; the independent regression suite determines correctness.

## Investigation

- [ ] Map the package, data flow, backends, configuration precedence, and video lifecycle before changing code.
- [ ] Run the original test suite and save the baseline result.
- [ ] Reproduce each reported symptom with a deterministic, minimal case.
- [ ] Trace symptoms across preprocessing, geometry, inference backends, postprocessing, tracking, timing, metrics, configuration, and video processing.
- [ ] Record a root cause and a minimal repair plan for every reproduced issue.
- [ ] Do not hide a failure by relaxing, deleting, skipping, or weakening a test.

## Correctness repairs

- [ ] Make resize and padding transformations correct for square and rectangular images.
- [ ] Restore boxes to original image coordinates using the exact transform used during preprocessing.
- [ ] Keep PyTorch and ONNX input layout, color conversion, scaling, and normalization consistent.
- [ ] Make overlap suppression respect class identity and deterministic tie-breaking.
- [ ] Preserve track identity through the documented short occlusion interval and expire stale tracks at the documented boundary.
- [ ] Measure asynchronous accelerator work only after the required synchronization point; label unavailable device timings clearly.
- [ ] Aggregate metrics from sufficient statistics so changing batch partition does not change the result.
- [ ] Apply configuration overrides in the documented precedence order and preserve default values.
- [ ] Bound retained video frames and release per-frame buffers during streaming.
- [ ] Verify that interacting fixes work through the end-to-end inference pipeline.

## Regression tests and engineering quality

- [ ] Add deterministic tests for rectangular geometry, transform round trips, and boundary coordinates.
- [ ] Add backend preprocessing parity tests with exact and tolerance-based comparisons stated.
- [ ] Add class-aware overlap tests, including equal scores and different classes.
- [ ] Add track creation, continuation, missed-frame, expiration, and reappearance tests.
- [ ] Add timing tests using an injectable synchronization function so tests need no GPU.
- [ ] Add metric tests across uneven batch sizes and empty inputs.
- [ ] Add configuration tests for every precedence layer and unknown keys.
- [ ] Add a bounded-memory video test over a long synthetic stream.
- [ ] Add an integration regression covering multiple repaired modules together.
- [ ] Keep fixes scoped, typed, documented, and compatible with existing public interfaces.
- [ ] Do not hard-code supplied fixture values or special-case test inputs.
- [ ] Run all public and private regression tests after the final code change.

## Verification report

- [ ] Include before/after reproduction commands and actual test output.
- [ ] Include backend parity and metric comparisons when the relevant runtimes are installed.
- [ ] Measure bounded memory over a sustained synthetic stream and state the measurement method.
- [ ] Document each root cause, changed modules, tests, and remaining limitations.
- [ ] Link every reported result to a command log or artifact and identify any unavailable GPU-only measurement.
