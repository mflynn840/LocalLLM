---
name: cmake
description: Use when configuring or debugging a CMake project; covers presets, toolchains, builds, and CTest.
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

