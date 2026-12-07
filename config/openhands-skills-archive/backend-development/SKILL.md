---
name: backend-development
description: Use for backend development; Trace a request through validation, transaction and response.
---

Trace a request from routing through validation, authorization, business logic, transaction and response. Identify state changes and external calls, preserve compatibility and ensure errors roll back or report partial completion. Verify the public behavior with isolated dependencies and representative failure paths.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
