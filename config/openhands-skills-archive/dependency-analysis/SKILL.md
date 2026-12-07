---
noteId: be8a6f86ed3111f18cc4bf548aaf502a
tags: []
name: dependency-analysis
description: Use for dependency analysis; Inspect manifests and lockfiles.
---

Inspect manifests, lockfiles, direct and transitive dependencies and platform constraints. Trace the conflicting requirement to the package that introduces it, reproduce resolution in a disposable environment, and choose the smallest compatible change. Check license and security implications when relevant and preserve unrelated pins.

## Workflow

1. Identify the language manifests and lockfiles that define resolved dependencies; distinguish direct declarations from transitive packages.
2. Trace imports and runtime entry points. For Python repositories, `openhands-cap deps .` reports a static import graph and candidate cycles. Confirm suspicious edges in source because dynamic imports and namespace packages can be missed.
3. For a risky upgrade, compare the current lock, compatibility range, release notes, supported runtime, and transitive constraints before changing a pin.
4. Run the narrow resolver or package-manager check, then the tests that exercise affected integration boundaries.

## Verification and failure modes

Report the manifest, lockfile, resolver result, and any unresolved transitive risk. Do not call a declared requirement an installed version. Do not infer that an import cycle is a runtime cycle without checking import timing and package initialization.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
