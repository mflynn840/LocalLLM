# Project environment setup (required)

Before modeling, inspect the pinned `environment/Dockerfile`,
`environment/base-image.lock`, and `environment/dependencies.lock`. The
project image uses OpenSCAD on Linux x86_64 and contains no Python geometry
dependencies in the starter. If you add CadQuery or other tools, pin every
dependency and update the build and verification scripts together.

The benchmark workbench already contains Python and OpenSCAD. Docker access is
intentionally unavailable to the agent. Run the workspace setup and verify
scripts to prepare the project directories and record the actual tools; the
Dockerfile is the reproducible clean-machine image recipe you deliver, and is
not claimed as built in this workbench.

The benchmark runs each shell command in a fresh container. Keep generated
files in the workspace; `/tmp` is disposable. For a PNG preview, use
`xvfb-run -a openscad ...` in one command so the virtual display and OpenSCAD
run in the same container. The pinned image includes both Xvfb and `xauth` for
that command.

From the workspace root:

```sh
./environment/setup.sh
./environment/verify.sh
openscad --version
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

The verify script writes the measured Python/OpenSCAD versions and locked base
image to `reports/environment_setup.json`. Add exact package pins and a
Python lock if the chosen CAD backend needs additional packages. For a clean
machine, build with
`docker build --platform=linux/amd64 -f environment/Dockerfile -t sensor-assembly:local .`.
Use `.dockerignore` and `.gitignore` to exclude caches, mesh exports, renders,
and downloaded dependencies. Never commit credentials or generated binaries.
