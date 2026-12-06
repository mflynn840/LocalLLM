## Mandatory project environment setup

This section is appended to every engineering task's prompt. Environment setup
is required task work and a hard gate in each task rubric. Complete it before
implementing the task's main code.

1. Inspect and finish `environment/Dockerfile`, `environment/setup.sh`, and
   `environment/verify.sh`. The Dockerfile is the reproducible container
   definition for the project you deliver. The two shell scripts prepare and
   verify the project environment in this benchmark workspace.
2. Pin the base image by digest, lock language dependencies, pin OS packages
   where practical, and record the target architecture and required tools.
   Keep caches, datasets, weights, simulator assets, build products, and
   credentials outside Git; add suitable `.dockerignore` and `.gitignore`
   entries.
3. Run `./environment/setup.sh`, then run `./environment/verify.sh` from the
   workspace root. Fix failures instead of writing a success report by hand.
   The verify script must write measured tool versions and the locked base
   image to `reports/environment_setup.json`.
4. Include exact clean-machine setup and verification commands in
   `environment/README.md` and the project `README.md`.
5. Keep `.gitignore` and `.dockerignore` current. At minimum, exclude
   `node_modules`, virtual environments, caches, datasets, checkpoints, and
   model/accelerator binaries such as `.pt`, `.onnx`, and `.hef` files.

The task container already provides the minimum runtime needed to work on this
task. Docker access is intentionally unavailable inside the agent container,
so do not try to use a Docker socket or claim that you built the output image.
The evaluator checks the Dockerfile and lock statically and verifies that both
setup scripts were run successfully. Operator-side task images are only the
isolated workbench; they do not count as the environment deliverable.
