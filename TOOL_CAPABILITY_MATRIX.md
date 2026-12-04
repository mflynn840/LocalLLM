---
noteId: "97e0f212edf811f18cc4bf548aaf502a"
tags: []

---

# Tool capability matrix

Verification is scoped to the installed SDK and active local model, not every
model advertised by the router. Detailed evidence is in TEST_PLAN.md and the
Phase 7 report.

| Capability | Implementation choice | Verification / limit |
| --- | --- | --- |
| Registry, schemas, discovery | Native SDK | Runtime audit exports registered, available, usable and exposed states plus exact schemas. |
| Terminal and processes | Native SDK, existing WSL bridge | Host PTY/socket/SSH integration tests; actual agent terminal calls; durable execution wrapper tests. |
| Editing and text search | SDK file_editor, apply_patch, glob, grep; local file-edit/repo MCP | Agent multi-file changes and tests; stale/concurrent revision and path-escape checks. Extra SDK tools are omitted in 8K mode. |
| Semantic definition/reference search | Serena 2.1.0 / Pyright 1.1.403 | Live symbol lookup and model-driven acceptance; REPL contract discovered from the server. |
| Planning | SDK task_tracker | Model-driven coding fixture records a task plan; final completion status is tracked separately from artifact correctness. |
| Skills | SDK invoke_skill and task-based metadata selection | 145 bundled skills load; focused real-agent invocation and executable shared helpers pass. General model adherence varies. |
| Tool repair | SDK validation plus native consecutive-error pause budget | Malformed arguments observed in a real run; fault-injection acceptance verifies recovery and limits separately. |
| Context | SDK condenser and persistence | Actual tokenizer counts; output reservation; forced-compaction and resume acceptance. Large advertised windows are accounting budgets, not proof of backend capacity. |
| MCP lifecycle | Native per-provider SDK clients | Real dynamic discovery, runtime add, timeout recovery, crash isolation and child cleanup in native and Canvas environments. |
| Versioned documentation | Context7 HTTP MCP | Version-specific CPython reference with upstream source attribution and API implementation fixture. Hosted service cannot be version-pinned locally. |
| Browser | Playwright MCP 0.0.86 | Headless local application, navigation, interaction and observed DOM output. Extension-based Browser MCP requires user pairing. |
| Search/retrieval | Existing SearXNG + search/fetch MCP | Live search; guarded retrieval contract and provider availability are reported separately. |
| GitHub | Existing configurable integration | Credential-dependent; no credentials are invented or external writes performed. |
| Artifacts and telemetry | SDK state plus private journal / openhands-exec | Metadata, content hashes, complete command outputs and bounded retrieval survive process boundaries. |
| Delegation | Existing supervisor with isolated Canvas worktrees | One active worker, bounded reviews, atomic checkpoint/resume tests and live worktree acceptance. No automatic merge or adversarial filesystem sandbox. |
| ML, vision, RF, robotics, performance | Existing shared helpers and executable skills | Reproducible synthetic pipeline, held-out regression, image geometry, IQ power, identity rotation and equivalence/timing checks. No physical hardware or production dataset validation. |
