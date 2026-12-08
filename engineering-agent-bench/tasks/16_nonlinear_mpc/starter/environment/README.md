# Project environment setup (required)

This repair task starts with a Python 3.12 project that uses the standard
library. Before touching the defects, inspect the pinned `Dockerfile` and
`base-image.lock`, map the package and run the baseline tests. If you add an
external dependency, pin it in a generated lock file and update
`dependencies.lock`, the Dockerfile, setup script, and verification script.

The benchmark workbench already provides the pinned Python runtime and has no
Docker socket. `setup.sh` prepares the repository without downloading model
weights; `verify.sh` records the active runtime and writes
`reports/environment_setup.json`. The Dockerfile is the reproducible image
recipe you deliver. Do not claim that it was built inside the workbench.

Run from the workspace root before implementation:

```sh
./environment/setup.sh
./environment/verify.sh
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

The exact base image and measured Python version are included in the setup
report. Build the finished project image on a Docker-enabled host with
`docker build --platform=linux/amd64 -f environment/Dockerfile -t edge-inference-repair:local .`.
This is the clean-machine build command for the repair environment.
Keep environments, caches, datasets, checkpoints, and model binaries out of
Git and out of the Docker context using the supplied ignore files.
