---
noteId: be8a9693ed3111f18cc4bf548aaf502a
tags: []
name: frontend-design
description: Use for frontend design; Map primary user actions and information hierarchy.
---

Identify user tasks, content hierarchy, existing visual language and target viewports. Design the primary interaction and states before adding decoration. Use semantic controls, readable contrast and responsive layouts; inspect real content and keyboard flows in a rendered browser when requested.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
