---
noteId: be8a6f84ed3111f18cc4bf548aaf502a
tags: []
name: data-visualization
description: Use for data visualization; Choose encodings matching units and comparisons.
---

Select encodings appropriate to the comparison and data type. Validate aggregation, units, axes, missing values and uncertainty against source data. Use readable labels and accessible colors, and inspect the final rendered figure at its intended size.

## Workflow

1. Establish the source, schema, units, identity keys, timestamp policy, and data revision. Preserve a small sanitized fixture for reproducible checks.
2. Inspect types, missing values, duplicates, ranges, category balance, and row counts before transformation.
3. Validate joins, grouping, split boundaries, and output schema with explicit invariants; do not infer correctness from a few sample rows.
4. Run the pipeline on a bounded fixture, then on the intended scope, and compare row counts and key summaries at each stage.

## Verification and failure modes

Report rejected or imputed rows and preserve provenance. Watch for timezone/units errors, duplicate keys, silent coercion, split leakage, and sorting assumptions. Avoid printing private records or credentials in diagnostics.
