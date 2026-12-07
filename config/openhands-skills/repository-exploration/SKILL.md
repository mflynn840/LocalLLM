---
name: repository-exploration
description: Use when mapping a repository before a change; traces entry points, callers, configuration, and tests.
---

Read project instructions and Git status, then identify language manifests, build entry points, executable entry points and tests. Trace one request or data flow through its actual call sites and configuration. Report important files with evidence and mark uncertain relationships instead of guessing.

## Workflow

1. Confirm the repository root and whether requested files are tracked, generated, vendored, or ignored.
2. Search for the named symbol or a distinctive topic once. Follow imports and callers from the best hit, then read only the relevant ranges.
3. Use `openhands-cap tree`, `deps`, or `complexity` when a structural summary or dependency hypothesis will save repeated manual scans. Treat the Python graph as an approximation.
4. Record a short path map with the entry point, implementation, configuration, and tests before proposing a change.

## Verification and failure modes

Check that each claim points to an observed path and line or tool result. A search miss can mean ignored, generated, or unindexed content; check the path directly with the terminal before concluding it is absent. Avoid treating vendored examples or evaluation fixtures as active application behavior.

For helper commands and their limits, read [capability-tools.md](references/capability-tools.md). Scripts are invoked deliberately and never run on skill load.
