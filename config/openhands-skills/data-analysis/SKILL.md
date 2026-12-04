---
name: data-analysis
description: Use for data analysis; Audit schema, units and missingness.
---

Inspect source provenance, schema, units, missing values, duplicates and sampling process. State the question and unit of analysis, use reproducible transformations, and independently check aggregates. Report sample counts, assumptions, uncertainty and sensitivity to exclusions without exposing sensitive rows.

## Workflow

1. Establish the source, schema, units, identity keys, timestamp policy, and data revision. Preserve a small sanitized fixture for reproducible checks.
2. Inspect types, missing values, duplicates, ranges, category balance, and row counts before transformation.
3. Validate joins, grouping, split boundaries, and output schema with explicit invariants; do not infer correctness from a few sample rows.
4. Run the pipeline on a bounded fixture, then on the intended scope, and compare row counts and key summaries at each stage.

For a Jupyter notebook, use `openhands-cap notebook PATH` to inspect cell types, code volume, execution counts, and saved output presence without running cells. Inspect notebook code deliberately before any execution; notebook kernels can perform arbitrary filesystem, network, and system actions.

## Verification and failure modes

The shared CLI reference is [capability-tools.md](../repository-exploration/references/capability-tools.md). The notebook command is structural evidence only: saved outputs may be stale, and metadata does not establish that the notebook reproduces.

Report rejected or imputed rows and preserve provenance. Watch for timezone/units errors, duplicate keys, silent coercion, split leakage, and sorting assumptions. Avoid printing private records or credentials in diagnostics.
