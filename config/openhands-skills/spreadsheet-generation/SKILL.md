---
noteId: be8ae4b6ed3111f18cc4bf548aaf502a
tags: []
name: spreadsheet-generation
description: Use for spreadsheet generation; Separate inputs and formulas.
---

Identify inputs, units, formulas and expected totals. Keep source data distinct from calculations, use clear labels and preserve formulas when required. Recalculate with an independent reference, inspect formatting and empty cells, and avoid modifying original files.

## Workflow

1. Establish the source, schema, units, identity keys, timestamp policy, and data revision. Preserve a small sanitized fixture for reproducible checks.
2. Inspect types, missing values, duplicates, ranges, category balance, and row counts before transformation.
3. Validate joins, grouping, split boundaries, and output schema with explicit invariants; do not infer correctness from a few sample rows.
4. Run the pipeline on a bounded fixture, then on the intended scope, and compare row counts and key summaries at each stage.

## Verification and failure modes

Report rejected or imputed rows and preserve provenance. Watch for timezone/units errors, duplicate keys, silent coercion, split leakage, and sorting assumptions. Avoid printing private records or credentials in diagnostics.
