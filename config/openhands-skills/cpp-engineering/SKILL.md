---
name: cpp-engineering
description: Use when changing C or C++ code; covers ownership, ABI, concurrency, compiler behavior, and sanitizers.
---

Inspect the compiler, language standard, target platform, build presets and public interfaces before editing. Trace object ownership, lifetimes, exception guarantees and thread boundaries across callers. Preserve ABI and serialized formats where the task requires compatibility.

Reduce crashes or corruption to a small reproducer. Use compiler warnings and, when available for the target, address and undefined-behavior sanitizers; use a debugger to establish the first invalid operation rather than treating a later crash as the cause. Check integer overflow, bounds, alignment, dangling references and iterator invalidation.

Make ownership explicit with existing project conventions. Consider copy and move behavior, resource cleanup and error propagation on partial failure. Avoid introducing compiler-specific behavior without a documented fallback. For concurrency, inspect shared state and lock order rather than relying on timing.

When checks are in scope, configure an isolated build, compile affected targets, run the relevant tests and rerun the reproducer. Report compiler, flags, platform, command and any sanitizer or hardware limitation.

