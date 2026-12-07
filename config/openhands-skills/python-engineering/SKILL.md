---
name: python-engineering
description: Use when building or troubleshooting Python code; covers runtime behavior, packages, APIs, and compatibility.
---

Inspect the project's Python constraint, environment, dependency manifests, lockfile and entry points. Reproduce with the project's interpreter and capture the full traceback. Trace the affected call path, data types, exception handling, context managers and compatibility expectations before editing.

For dependency failures, distinguish missing packages, incompatible versions, interpreter mismatch and native-extension platform problems. Resolve the specific constraint without upgrading unrelated packages or mutating a global environment. For async code, identify event-loop and task ownership and check cancellation cleanup.

Preserve public API and existing formatting conventions. When verification is in scope, run focused behavior checks and the project's configured type or lint commands, then inspect the diff. Report interpreter, commands, outcomes and any unavailable dependency.

