## Required environment bootstrap

Read `environment/README.md` first. Before task implementation, run:

```sh
./environment/setup.sh
./environment/verify.sh
```

These commands prepare the run-specific workspace and record actual versions;
update the Dockerfile and dependency locks when you add tools. The benchmark
provides its workbench image, while the Dockerfile and scripts are deliverables
for reproducing the project environment on a clean machine.

# YOLO26 COCO and Hailo-8 deployment

This starter is copied to the task workspace root. Implement the lifecycle in
`PROMPT.md` and `REQUIREMENTS.md`. The framework-independent data, COCO summary,
and latency contracts are in `src/detection/contracts.py`.

## Local contract checks

```sh
unset VIRTUAL_ENV
export UV_PROJECT_ENVIRONMENT=.venv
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
must match the Hailo-8 DFC 3.x generation. The runtime target is an ARM64
Jetson with matching HailoRT and firmware. Do not put vendor packages or
credentials in the repository. Keep the training, calibration, model-selection,
and final evaluation manifests disjoint and hash-backed. Save the selected HEF
as `artifacts/hef/yolo26n_hailo8.hef`.

Only actual task-run artifacts support a training or deployment claim. The
independent evaluator checks data contracts, report structure, and artifact
presence. If `ENGBENCH_HAILO_SSH_TARGET` is configured on the harness host, it
transfers only the selected HEF and runs a fixed HailoRT CLI hardware smoke on
the Jetson. It does not run submission code on the Jetson or forward SSH
credentials into the agent container. Actual COCO training, accuracy, and
full-runtime behavior remain separately evidenced task requirements.
