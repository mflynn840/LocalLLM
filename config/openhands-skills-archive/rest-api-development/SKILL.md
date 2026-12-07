---
noteId: be8ae4b0ed3111f18cc4bf548aaf502a
tags: []
name: rest-api-development
description: Use for rest api development; Specify resource identity and status codes.
---

Inspect the existing API schema, clients and versioning conventions. Define request validation, authentication, response shapes, status codes, idempotency and pagination as applicable. Preserve existing consumers, distinguish malformed input from conflicts and dependency errors, and exercise actual HTTP boundaries.

## Workflow

1. Identify clients, schema version, authentication, authorization, data ownership, and compatibility guarantees. Find the contract source and real callers.
2. Specify success and validation errors, conflict behavior, idempotency, pagination, retries, and rate limits where relevant.
3. Update implementation, schema, generated clients, and examples together. Add contract tests for old and new clients before changing a published interface.
4. Validate request and response schemas and run a representative client through the actual route.

## Verification and failure modes

Check auth failures, malformed payloads, duplicate retries, empty results, pagination edges, and backward compatibility. A schema that parses does not guarantee semantic compatibility or correct authorization. Never log tokens or sensitive request bodies.
