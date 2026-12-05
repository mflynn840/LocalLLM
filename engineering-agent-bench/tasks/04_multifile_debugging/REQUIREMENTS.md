# Acceptance requirements

## Compatibility and correctness

- Keep the callable signatures and documented types in `starter/src/edge_inference/` unless a compatibility-preserving extension is needed.
- Treat boxes as `xyxy` coordinates in pixels and dimensions as `(width, height)`; preserve aspect ratio when letterboxing and invert the exact applied transform.
- Produce equivalent RGB normalization in both backend adapters, including endpoints 0 and 255.
- Apply non-maximum suppression within a class; use deterministic score ordering for ties.
- Keep track IDs stable through the configured number of missed frames and document the exact expiration boundary.
- For asynchronous work, invoke the supplied synchronization callback before starting and after completing the timed operation.
- Aggregate accuracy as total correct divided by total samples, including uneven batch sizes; reject malformed or zero-sized batches.
- Apply configuration layers in this order: defaults, file values, command-line values.
- Retain at most `max_frames` most-recent frames and release older frame references.

## Tests and evidence

- Do not add runtime dependencies or download model weights for this task.
- Add regression tests for normal, boundary, invalid, and rectangular/uneven cases where applicable.
- Keep the test suite deterministic and runnable using Python 3.12 standard-library `unittest`.
- The supplied public tests are expected to fail on the baseline. Run them with:

  ```sh
  PYTHONPATH=starter/src python -m unittest discover -s public_tests -v
  ```

- Run your added tests with:

  ```sh
  PYTHONPATH=starter/src python -m unittest discover -s starter/tests -v
  ```

- Save the repair report as `reports/repair_report.md`; distinguish measured results from estimates and unavailable accelerator-only behavior.
