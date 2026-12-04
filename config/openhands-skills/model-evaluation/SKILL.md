---
name: model-evaluation
description: Use for model evaluation; Choose metrics from decision costs.
---

Define the prediction target, unit of analysis and baseline before evaluation. Prevent leakage by splitting at the correct subject, time or group boundary. Report the selected primary metric, per-group failure cases, uncertainty and sample counts, and reserve the test set for the final frozen configuration.

## Workflow

1. Fix the evaluation dataset revision, preprocessing, class order, decision threshold, and random seed. Keep model selection data separate from final test data.
2. Save row-level truth and predictions, then use `openhands-cap metrics FILE --truth truth --prediction prediction` for a deterministic confusion matrix, per-class precision/recall/F1, accuracy, and macro-F1.
3. Compare to a documented baseline and report confidence intervals or repeated-seed variability where sample size supports it.
4. Inspect errors by subgroup and verify label encoding before interpreting aggregate scores.

## Verification and failure modes

Check that every row maps to one prediction and labels match the declared class order. Accuracy can hide minority-class failures; macro averages can hide calibration and ranking problems. Do not tune on the final test set.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
