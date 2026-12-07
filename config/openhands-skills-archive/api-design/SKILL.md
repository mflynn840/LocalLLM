---
name: api-design
description: Use for api design; Specify consumers, errors and compatibility requirements.
---

Identify consumers, resource identities, schema versions, authentication and compatibility expectations. Specify success, validation failure, conflict and retry semantics, including idempotency and pagination where relevant. Check generated clients and existing callers before changing a contract.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
