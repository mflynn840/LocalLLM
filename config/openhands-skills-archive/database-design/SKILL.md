---
noteId: be8a6f85ed3111f18cc4bf548aaf502a
tags: []
name: database-design
description: Use for database design; Derive invariants and access patterns.
---

Identify entities, invariants, access patterns and expected scale. Choose keys, constraints, relationships and indexes that enforce requirements while accounting for write cost. Plan compatibility and migration for existing rows, rehearse on a disposable copy, and document rollback limitations.

## Workflow

1. Inspect the database engine/version, schema, indexes, current migration state, transaction model, and backup/rollback procedure. Use read-only access for investigation.
2. Trace the application query and its constraints. Estimate lock duration and data volume before proposing a migration.
3. Make schema changes repeatable and safe for the current and next application versions; preserve data and define rollback behavior.
4. Validate on a disposable or staging database, then check query plans, constraints, migration idempotency, and application-level behavior.

## Verification and failure modes

Test nulls, duplicates, large tables, concurrent writes, partial failure, and backward/forward compatibility. Do not run destructive SQL on a live database without explicit direction and a reviewed backup path.
