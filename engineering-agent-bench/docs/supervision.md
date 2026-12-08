# Supervisor and reprompting

A supervisor can review an agent's attempted final response and send a follow-up instruction while the same run is active. Configure it in task YAML, inline in an experiment YAML, by supervisor name, or by a YAML file supplied to `bench run --supervisor`. The default is `mode: none`. A supervisor's decision and the agent's claims do not establish correctness: the independent evaluator still scores the final snapshot.

## Public checklist mode

`rules` is the deterministic alias for checklist supervision. It examines only
unchecked public checklist boxes and issues a bounded, reproducible follow-up
instruction; it does not infer correctness or access private evaluator data.
Use it for comparable multi-attempt runs:

```yaml
supervisor:
  mode: rules
  checklist_path: CHECKLIST.md
  max_reprompts: 3
```

```yaml
supervisor:
  mode: checklist
  checklist_path: CHECKLIST.md
  max_reprompts: 2
  max_feedback_chars: 4000
```

The checklist must be an **agent-visible public file** in the task directory or starter workspace. The harness copies a public task-root checklist into the workspace, tells the agent its path, and detects unchecked `[ ]` items after an attempted final response. If items remain, it asks the agent to continue and update the checklist. Checked boxes are agent claims, not independent proof. If no boxes remain, the supervisor stops reprompting; if the cap is reached, it records that fact and proceeds to evaluation. Checklists larger than 16,000 bytes fail review instead of silently ignoring their tail.

The imported `private_evaluation/` checklists and debugging answer key are intentionally **not** agent-visible. Do not point a supervisor at private evaluation material. Create a public checklist that does not reveal hidden tests or defect manifests. The smoke task has a public example.

```bash
uv run bench run --task smoke --model fake --supervisor checklist
# Equivalent custom configuration:
uv run bench run --task smoke --model fake --supervisor path/to/supervisor.yaml
uv run bench experiment run configs/experiments/supervised_smoke.yaml
```

## Model reviewer

```yaml
supervisor:
  mode: model
  review_model: frontier_example
  checklist_path: CHECKLIST.md  # optional
  max_reprompts: 2
  max_review_requests: 3
  max_review_input_bytes: 150000
  max_review_generated_tokens: 1500
  review_timeout_seconds: 60
  max_feedback_chars: 4000
  share_tool_output: false
```

Copy and edit `configs/models/frontier_example.yaml` to select a real OpenAI-compatible frontier endpoint and model, and put its key in the environment variable named by `api_key_env`. Update `review_model` to the configuration filename without `.yaml`. The placeholder endpoint is intentionally invalid. Run with `--supervisor frontier_example` or an explicit YAML file.

The reviewer receives the public task prompt, optional public checklist, the attempted final answer, and recent tool names and success states. Tool output is excluded by default; `share_tool_output: true` explicitly shares recent truncated outputs, which may contain sensitive task data. Private evaluator files, scores and tests are not supplied. The reviewer must return a JSON decision (`continue` with an instruction, or `finish`); invalid, truncated, failed or over-budget reviews stop the run with a supervisor failure and preserve partial artifacts for independent evaluation.

Supervisor input and generated tokens, their source and completeness, review count, reprompts and wall time are recorded separately in `metrics/summary.json` and `logs/supervisor.jsonl`. Supervisor time and manual wait are included in the agent wall-clock budget; supervisor tokens are separate from agent token limits. Different supervisor modes or reviewer models make results less directly comparable and appear in experiment reports and exports.

## Manual reviewer

```yaml
supervisor:
  mode: manual
  checklist_path: CHECKLIST.md  # optional
  max_reprompts: 2
  manual_wait_seconds: 300
```

Start a run with `--supervisor manual`. The CLI prints the run ID as soon as it is created. When the agent attempts to finish, inspect the request with the CLI or read `runs/RUN_ID/supervisor/request.json` and the public run logs, then respond from another terminal:

```bash
uv run bench run review RUN_ID
uv run bench run supervise RUN_ID --message 'Continue by testing and fixing the remaining requirements.'
# Or accept the current submission for independent evaluation:
uv run bench run supervise RUN_ID --finish
```

Exactly one of `--message` or `--finish` is required. A review waits for at most the smaller of `manual_wait_seconds` and the remaining agent wall time. Cancellation is supported. An unanswered review fails or times out and preserves partial work; conversation resumption after an interruption is not supported. Do not put credentials in review messages.

The request file includes bounded, redacted public task-prompt and final-response excerpts, checklist content when configured, truncation flags, and recent tool names and success states. Use the run workspace and logs for additional context.

External agents are restarted after a reprompt. The instruction is written to `SUPERVISOR_FEEDBACK.md` in their workspace and `BENCH_SUPERVISOR_FEEDBACK` names that file. Configure `resume_command` in the agent YAML if the external CLI supports resuming its session; otherwise the original command runs again and must read the feedback file. External-agent internal telemetry remains unavailable, and such runs require a productivity profile.
