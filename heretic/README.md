# Heretic source collection

These directories contain source snapshots for the Heretic tools. The `original/`
directory is the existing upstream source tree moved from `heretic-master/`; its
original commit was not recorded in the LocalLLM checkout. The other directories
were downloaded from the listed GitHub repositories at the recorded commits.

| Directory | Upstream | Snapshot commit |
| --- | --- | --- |
| `original/` | [p-e-w/heretic](https://github.com/p-e-w/heretic) | Existing LocalLLM snapshot |
| `heretic-gguf/` | [MoriNoNushi/heretic-gguf](https://github.com/MoriNoNushi/heretic-gguf) | `a3c991512aea77c7009c3e4d7c74ce7c27108fa0` |
| `heretic-nx/` | [0xZKnw/heretic-nx](https://github.com/0xZKnw/heretic-nx) | `bc487ed187cd4c396beb0da9ab74e8716389a2f0` |
| `abliterate.cpp/` | [kabachuha/abliterate.cpp](https://github.com/kabachuha/abliterate.cpp) | `7b6cb9ce99077ec8d46989b295dd0057d3bb4c54` |
| `heretic-win-amd/` | [Matlan1/heretic-win-AMD](https://github.com/Matlan1/heretic-win-AMD) | `e50885ea161cb2b261a5a5be02c2ad4eeefcec7a` |

The source folders are unpacked into this repository so LocalLLM tracks their
contents with the rest of the checkout. `scripts/heretic.sh` sets up and runs the
Python package under `original/`.
