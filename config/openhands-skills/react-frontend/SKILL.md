---
noteId: be8abda6ed3111f18cc4bf548aaf502a
tags: []
name: react-frontend
description: Use for react frontend; Trace state ownership and effect dependencies.
---

Inspect component ownership, state transitions, routing and existing design conventions. Trace rendering, effects, cleanup and loading/error/empty states; avoid stale dependencies and race conditions. Exercise representative interactions, keyboard focus and responsive layouts when verification is in scope.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
