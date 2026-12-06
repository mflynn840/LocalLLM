# Project environment setup (required)

Before implementing gameplay, inspect the pinned Node base image, Chromium
package pin, `package.json`, and `package-lock.json`. Preserve the lockfile and
use `npm ci` for clean installs. If dependencies change, update the lockfile
and Dockerfile together. Keep the installed `node_modules` tree out of Git.

The benchmark workbench already provides Node and npm. Docker is unavailable
inside the agent container, so `setup.sh` installs the locked project
dependencies in this workspace and `verify.sh` checks the installed runtime
and writes `reports/environment_setup.json`. The Dockerfile is the reproducible
clean-machine image recipe; do not claim you built it from inside this
workbench.

Run from the workspace root before coding:

```sh
./environment/setup.sh
./environment/verify.sh
npm run typecheck
npm test
npm run build
```

The scripts use `npm ci`, never `npm install`, so the exact dependency tree is
reconstructed from the committed lock. The verify report records the locked
base image plus Node, npm, and Chromium versions. The project image can be
built on a Docker-enabled host with
`docker build --platform=linux/amd64 -f environment/Dockerfile -t factory-game:local .`.
The supplied ignore files keep dependencies, caches, build output, and large
model/dataset artifacts out of source control and the Docker build context.
