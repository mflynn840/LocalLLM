---
noteId: be8ae4b7ed3111f18cc4bf548aaf502a
tags: []
name: sql-engineering
description: Use for sql engineering; Inspect indexes and cardinality.
---

Inspect schema, indexes, constraints, data distribution and transaction isolation. Verify correctness with nulls, duplicates and boundary rows before tuning. Use query plans and representative data to identify scan or join costs, parameterize inputs, and compare results and timings without modifying production data during investigation.

## Workflow

1. Inspect the database engine/version, schema, indexes, current migration state, transaction model, and backup/rollback procedure. Use read-only access for investigation.
2. Trace the application query and its constraints. Estimate lock duration and data volume before proposing a migration.
3. Make schema changes repeatable and safe for the current and next application versions; preserve data and define rollback behavior.
4. Validate on a disposable or staging database, then check query plans, constraints, migration idempotency, and application-level behavior.

## Verification and failure modes

Test nulls, duplicates, large tables, concurrent writes, partial failure, and backward/forward compatibility. Do not run destructive SQL on a live database without explicit direction and a reviewed backup path.
