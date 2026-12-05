---
noteId: "97e0f211edf811f18cc4bf548aaf502a"
tags: []

---

# OpenHands architecture and extension boundaries

Canvas uses SDK/tools 1.63.1 for tool registration, validation, execution,
MCP, skills, condensation and conversation persistence. My PC mode sends PTY
traffic to the WSL bridge; the SDK and other tools remain in Docker. The
native CLI runs the SDK directly as the host user.

`local_execution.py` selects task-relevant skills and MCP providers at Canvas
launch. The native runner also selects up to five skill descriptions and leaves
the full bundle available on disk. Output capacity is reserved separately from
input context. Native 8K mode uses only the core tool set and a 1K output
reserve; larger sessions also expose apply_patch, glob and grep. These settings
do not change the inference server's context allocation.

The existing SDK creates one connection per MCP provider, isolates failed
startup and runtime calls, reconciles tools/list_changed notifications and
accepts runtime additions. This behavior is reused. Canvas registration is
centralized in `scripts/openhands/configure-openhands-mcp.py`; the native CLI accepts
independent schema-validated `--mcp-config` files. Invalid manifests and API
failures are fatal. Optional providers remain configured but disabled after a
failed probe, and are retried by the next configuration run. FastMCP server
configuration timeouts use milliseconds; connection-test deadlines use seconds.

Serena needs a language server, a writable UV tool directory and writable
cache. The registration script supplies the UV directory and enables Python
when Serena inferred no languages. REPL calls use `s.info` and `s.lsp`, with
expression results rather than print. Playwright uses an isolated context and
a writable output directory. The image makes the cache directory writable.

`openhands_runtime.py` adds metadata-only event journals, private content-hashed
observation artifacts, bounded retrieval, atomic checkpoints, exclusive
session locks and a consecutive-error pause budget. SDK conversation state
remains authoritative. `openhands-exec` captures complete stdout/stderr to
private files and records command, cwd, hashes, exit code, duration and timeout.
It cleans up its owned process group. Previews redact credential patterns;
raw output remains private and must be reviewed before sharing.

The file-edit service uses its own MCP 1.x API environment. Its cooperating
mutations are serialized before revision validation. Hash guards prevent
stale service writes, and bulk validation rejects a stale target before
committing any changes. An unrelated external editor can still race a file
replacement; this is not filesystem compare-and-swap.

The optional planner/reviewer orchestrator runs one worker at a time in
separate Git worktrees from committed HEAD. It passes only the assigned step,
bounds worker/review iterations, checkpoints worker IDs before polling, pauses
timed-out workers and resumes existing checkpoints. Worktree paths and reviews
remain available; changes are not automatically merged. WSL shared-workspace
mode is rejected for this workflow. An interrupted worker may need resuming
in Canvas before the supervisor checkpoint continues.

The native dependency snapshot is pinned in
`config/openhands-native-requirements.lock`. Other service/image dependencies
are documented separately; this is not a fully locked offline stack.
