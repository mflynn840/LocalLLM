# Running Tasks with Host Codex

The `codex` agent configuration launches a new `codex exec --ephemeral` process
for each attempt in the freshly created harness workspace. It uses the configured
LiteLLM provider with `openai.gpt-5.6-terra` and `xhigh` reasoning; `codex_host`
is the corresponding benchmark provenance label. Because Codex is an external agent,
the harness records wall time, output, artifacts, and evaluator results but
cannot collect its internal token or tool-call telemetry. Use productivity mode
only and compare it separately from native capability-mode agents.

The reviewed Codex adapter launches a dedicated Docker runner. It mounts only
the task workspace and forwards `LITELLM_API_KEY` only to the Codex process
environment; the harness redacts its value from logs and does not write it into
the workspace. The runner has no Docker socket or parent checkout mount, so a
Codex shell command cannot traverse from a task workspace into evaluator files.

## One-time setup

```bash
cd /home/michael.flynn_cn/Code/LocalLLM/engineering-agent-bench
export LITELLM_API_KEY='your-litellm-key'
codex doctor --network-only --summary
uv sync --dev
```

## Start a fresh task instance

```bash
./scripts/run_codex_task.sh impossible_spec
./scripts/run_codex_task.sh nonlinear_mpc --supervisor manual
```

Each command creates a fresh `runs/<run-id>/workspace/` from the task starter,
then starts a new non-persisted Codex session in that workspace. Codex uses an
external sandbox bypass inside the Docker-isolated runner. This is required on
hosts that disallow nested bubblewrap user namespaces. The host command remains
trusted because it is the reviewed static Docker invocation:
do not use this integration for hostile agents, and do not put secrets in the
task workspace.

## Start the supplied task set

```bash
./scripts/run_codex_experiment.sh
# Or choose another experiment YAML:
./scripts/run_codex_experiment.sh configs/experiments/codex_reliability_reasoning_suite.yaml
```

The supplied task set runs sequentially with rules supervision. When the public
checklist remains incomplete, the harness writes `SUPERVISOR_FEEDBACK.md` and
starts a new Codex attempt in the same run workspace. That follow-up is a fresh
Codex context by design, so the task files and feedback document are the
continuity mechanism.

Before running the supplied suite, its launcher builds the shared PyTorch/CIFAR
and C11 SPSC task images. This avoids evaluator-image failures after a Codex
agent has completed a task. Docker must be available to run this preparation.
