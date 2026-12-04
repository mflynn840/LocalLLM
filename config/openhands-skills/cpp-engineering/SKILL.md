---
noteId: 08b13e50ed3111f18cc4bf548aaf502a
tags: []
name: cpp-engineering
description: Use for cpp engineering; Develop and debug C and C++ code using the project's build and toolchain.
---

Inspect the compiler, language standard, target platform, build presets and public interfaces before editing. Trace object ownership, lifetimes, exception guarantees and thread boundaries across callers. Preserve ABI and serialized formats where the task requires compatibility.

Reduce crashes or corruption to a small reproducer. Use compiler warnings and, when available for the target, address and undefined-behavior sanitizers; use a debugger to establish the first invalid operation rather than treating a later crash as the cause. Check integer overflow, bounds, alignment, dangling references and iterator invalidation.

Make ownership explicit with existing project conventions. Consider copy and move behavior, resource cleanup and error propagation on partial failure. Avoid introducing compiler-specific behavior without a documented fallback. For concurrency, inspect shared state and lock order rather than relying on timing.

When checks are in scope, configure an isolated build, compile affected targets, run the relevant tests and rerun the reproducer. Report compiler, flags, platform, command and any sanitizer or hardware limitation.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
