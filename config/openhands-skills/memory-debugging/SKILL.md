---
name: memory-debugging
description: Use for memory debugging; Compare allocation snapshots under repeated work.
---

Determine whether growth is resident, virtual, GPU or cached memory. Reproduce over repeated bounded operations, compare snapshots or allocation traces, and identify retained references or ownership errors. For native code use suitable sanitizers or profilers when available; verify cleanup after exceptions and cancellation.

## Workflow

1. Confirm target environment, current state, service ownership, permissions, and recovery path before changing configuration.
2. Inspect health, logs, versions, resource limits, and network boundaries with read-only commands first. Keep credentials out of command output.
3. Make reversible, least-privilege changes in the existing configuration path. Validate syntax and resolved settings before restarting services.
4. Verify health and the user-visible operation after the change; record rollback steps and any remaining outage.

## Verification and failure modes

Account for startup ordering, stale state, permissions, port conflicts, and partial restarts. A running container does not prove its dependency or feature works. Avoid broad firewall, privilege, or data deletion changes.
