---
name: database-migrations
description: Use for database migrations; Rehearse on a disposable database containing legacy rows.
---

Inspect existing schema, constraints, data volume and active readers and writers. Plan compatible expansion and contraction, locking and backfill behavior, and realistic rollback. Rehearse on a disposable database with legacy rows, verify row counts and invariants, and avoid destructive production actions without authorization.

## Workflow

1. Inspect the database engine/version, schema, indexes, current migration state, transaction model, and backup/rollback procedure. Use read-only access for investigation.
2. Trace the application query and its constraints. Estimate lock duration and data volume before proposing a migration.
3. Make schema changes repeatable and safe for the current and next application versions; preserve data and define rollback behavior.
4. Validate on a disposable or staging database, then check query plans, constraints, migration idempotency, and application-level behavior.

## Verification and failure modes

Test nulls, duplicates, large tables, concurrent writes, partial failure, and backward/forward compatibility. Do not run destructive SQL on a live database without explicit direction and a reviewed backup path.
