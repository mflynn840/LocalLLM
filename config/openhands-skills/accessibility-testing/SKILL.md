---
name: accessibility-testing
description: Use for accessibility testing; Navigate with keyboard and inspect accessible names.
---

Determine applicable accessibility requirements and target browsers. Navigate using keyboard only, inspect focus order, visible focus and accessible names, and exercise forms and dynamic messages with assistive technology where available. Check contrast and zoom, report exact element and reproduction steps, and distinguish automated findings from manual coverage.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
