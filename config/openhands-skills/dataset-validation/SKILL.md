---
name: dataset-validation
description: Use for dataset validation; Check duplicates, labels and split overlap by entity and time.
---

Inspect schema, row counts, units, nulls, duplicate IDs and label distributions. Check train, validation and test overlap by entity and time. Trace suspicious examples to source data, document filtering and version hashes, and avoid exposing sensitive records in logs.

## Workflow

1. Identify the authoritative dataset revision, schema, units, label meaning, grouping key, and split policy before loading records.
2. For CSV data, run `openhands-cap csv FILE --class-column LABEL` to inspect bounded examples, empty fields, and class counts. Never treat sample rows as a full data audit.
3. Run `openhands-cap split-check FILE --id-column GROUP --split-column SPLIT` to find repeated group IDs across splits. Review whether the chosen ID represents the true leakage boundary.
4. Validate ranges, duplicate records, label mappings, file existence, and train/validation/test independence with project-specific checks.

## Verification and failure modes

Report row count, missing values, class distribution, rejected rows, and split overlaps. A clean ID check does not rule out near-duplicate images, time leakage, patient leakage, or preprocessing fit on held-out data.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
