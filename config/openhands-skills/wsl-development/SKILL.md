---
name: wsl-development
description: Use for wsl development; Identify which side owns the process and path.
---

Determine whether each process, path and network endpoint belongs to Windows, WSL or a container. Inspect mount options, ownership and line endings, and reproduce using temporary files on the affected filesystem. Verify path translation and loopback reachability in both directions without modifying unrelated Windows configuration.

## Workflow

1. Confirm target environment, current state, service ownership, permissions, and recovery path before changing configuration.
2. Inspect health, logs, versions, resource limits, and network boundaries with read-only commands first. Keep credentials out of command output.
3. Make reversible, least-privilege changes in the existing configuration path. Validate syntax and resolved settings before restarting services.
4. Verify health and the user-visible operation after the change; record rollback steps and any remaining outage.

## Verification and failure modes

Account for startup ordering, stale state, permissions, port conflicts, and partial restarts. A running container does not prove its dependency or feature works. Avoid broad firewall, privilege, or data deletion changes.
