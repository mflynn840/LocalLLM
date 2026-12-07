---
name: dashboard-development
description: Use for dashboard development; Define metric units and freshness.
---

Identify users, decisions, metric definitions, units and freshness requirements. Trace source data and aggregation to each displayed value. Implement loading, empty, stale and error states, support keyboard interaction and responsive layouts, and verify calculations with known fixtures.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
