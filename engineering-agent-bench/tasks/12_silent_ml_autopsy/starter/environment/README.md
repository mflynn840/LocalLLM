# Project environment setup (required)

This autopsy task uses Python 3.12, PyTorch, and torchvision. Before touching
the defects, inspect the pinned `Dockerfile`, `base-image.lock`, and
`requirements.lock`, map the package, and run baseline tests. Keep the pinned
PyTorch versions consistent across the Dockerfile and verification report.

The benchmark workbench uses the prebuilt `local-ai-craig-cifar100:1.0` image
and has no Docker socket. `setup.sh` checks the active runtime without
downloading data; `verify.sh` records the active runtime and writes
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
`docker build --platform=linux/amd64 -f environment/Dockerfile -t local-ai-craig-cifar100:1.0 .`.
This is the clean-machine build command for the PyTorch environment.
Keep environments, caches, datasets, checkpoints, and model binaries out of
Git and out of the Docker context using the supplied ignore files.
