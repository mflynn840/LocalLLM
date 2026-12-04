---
noteId: "38309c10ed3711f18cc4bf548aaf502a"
tags: []

---

# Agent coding evaluations

This suite extends the disposable OpenHands coding check with four tasks: an LRU cache, five repository bugs, an OpenCV shape pipeline, and differential-drive localization with an EKF. Each task gets a fresh workspace, a task contract, an independent behavioral grader, and saved evidence for subsequent human or LLM review. These are initial benchmarks, not a full implementation of all ten proposed evaluations.

Start the configured OpenHands stack and select the desired local model using the existing model configuration. Run from the checkout:

```sh
python3 benchmarks/code_eval/run.py --case lru --case debug
python3 benchmarks/code_eval/run.py --case vision --case robotics --python .venv/bin/python
python3 benchmarks/code_eval/run.py --case robotics --context 32768 --iterations 120 --timeout 7200
```

Omit `--case` to run all four. The agent environment needs the task dependencies (notably NumPy, OpenCV and plotting libraries for the numerical tasks); the selected grading Python separately needs NumPy and OpenCV. Installation is part of the agent task where needed. The workspace path must be accessible under the same path to the configured host terminal, as in `verify-openhands-coding.sh`. Use `--grade-only /absolute/workspace --case lru` to independently regrade an existing submission without a running model. Exit status is nonzero when automated checks or the agent process fail. Results, workspaces, captured agent events, submitted test output, and grading output are stored under `runtime/code-eval/`. The agent summary includes model, configured input context, timing and SDK stats when available. Context limit is not measured utilization; inspect SDK stats for available token usage. The context flag does not reconfigure the model server. Compare context configurations with separately configured backend limits; compactions are not currently measured.

The automated checks are partial evidence, not an overall benchmark pass: they do not establish algorithmic complexity or linked-list architecture, quality of explanations, test count, no data leakage, use of an actual EKF, visualizations, or autonomous conduct. In particular, the vision metrics use the model's own generated ground truth and therefore require manual review of its generator, scene difficulty, and detector; they cannot establish generalization to independently generated images. Robotics RMSE is measured against the submitted simulator and likewise requires review of sensor simulation and EKF implementation. Judge these remaining criteria using the retained files and transcript, and report them separately from the automated results. No model judge or weighted aggregate is supplied.

These tasks execute model-generated code and terminal commands with the configured OpenHands host-terminal permissions. A disposable workspace is **not a security sandbox**; only run trusted models in an appropriately isolated environment. Saved transcripts and workspaces may contain sensitive information; inspect before sharing. The separate checks are not secret from an agent with access to the checkout, and are intended to catch errors, not adversarial benchmark manipulation.
