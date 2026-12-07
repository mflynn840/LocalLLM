---
noteId: be8b0bc0ed3111f18cc4bf548aaf502a
tags: []
name: statistical-analysis
description: Use for statistical analysis; Identify sampling units and dependence.
---

Define hypothesis, unit of observation, sampling process and estimand before choosing a test. Inspect distributions, missingness, dependence and confounding, then report effect size and uncertainty alongside any significance test. Check assumptions and sensitivity to reasonable alternative analyses.

## Workflow

1. Establish the source, schema, units, identity keys, timestamp policy, and data revision. Preserve a small sanitized fixture for reproducible checks.
2. Inspect types, missing values, duplicates, ranges, category balance, and row counts before transformation.
3. Validate joins, grouping, split boundaries, and output schema with explicit invariants; do not infer correctness from a few sample rows.
4. Run the pipeline on a bounded fixture, then on the intended scope, and compare row counts and key summaries at each stage.

## Verification and failure modes

Report rejected or imputed rows and preserve provenance. Watch for timezone/units errors, duplicate keys, silent coercion, split leakage, and sorting assumptions. Avoid printing private records or credentials in diagnostics.
