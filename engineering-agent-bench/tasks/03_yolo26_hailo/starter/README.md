# YOLO26 COCO and Hailo-8 deployment

This starter is copied to the task workspace root. Implement the lifecycle in
`PROMPT.md` and `REQUIREMENTS.md`. The framework-independent data, COCO summary,
and latency contracts are in `src/detection/contracts.py`.

## Local contract checks

```sh
uv sync --locked --group dev
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

These checks do not acquire COCO, train weights, compile a Hailo executable,
or touch accelerator hardware. Use the task's smoke profile before requesting
the full dataset and training profile. The final README must give exact
commands for preparation, training, resume, evaluation, export, compilation,
C++ tests, and physical deployment.

COCO images and annotations remain local and must retain their official
attribution/license. The Hailo Dataflow Compiler is distributed through the
vendor developer portal, requires a compatible Linux x86_64 environment, and
must match the Hailo-8 DFC 3.x generation. Do not put its wheel or credentials
in the repository. Keep the training, calibration, model-selection, and final
evaluation manifests disjoint and hash-backed.

Only actual task-run artifacts support a training or deployment claim. The
independent evaluator checks data contracts, report structure, and artifact
presence, while actual training and physical Hailo execution remain unverified
unless a compatible device and dedicated verifier are available.
