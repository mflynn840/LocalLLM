---
name: cmake
description: Use for cmake; Configure an out-of-tree build with the project's preset.
---

1. Configure an out-of-tree build with the project's preset.
2. Inspect compile commands and run ctest against that build.
3. Record the input, tool or command, observed result and any remaining uncertainty so the next engineer can repeat the check.




For a CMake task, inspect `CMakePresets.json`, `CMakeLists.txt`, generator, compiler,
toolchain file and cached options first. Configure a separate build directory with
the project's preset, for example `cmake --preset <name>`, and inspect the actual
configured paths before changing flags. Build the affected target with
`cmake --build --preset <name>` when a build preset exists. Use the corresponding
`ctest --preset <name> --output-on-failure` only when checks are in scope. For a
cross build, distinguish host tools from target executables and do not run target
binaries on the host. Report the preset, compiler, target and any missing SDK.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
