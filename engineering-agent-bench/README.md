# Engineering Agent Benchmark Harness

This repository is an engineering-agent benchmark harness with sixteen engineering task packages plus a deterministic smoke task. The suite covers robotics, CAD, YOLO/Hailo, debugging, browser systems, DSP correctness, integer-only inference, manifold estimation, streaming refactors, CRAIG coreset training, feasibility reasoning, silent ML failures, lock-free concurrency, adversarial reviews, analytical autograd, and nonlinear MPC. Each package includes an agent-facing design, runnable starter, public checklist, contract tests, independent evaluator, and YAML scoring rubric.

Task-package readiness and runtime readiness are separate. The software-only debugging and game checks can run with the supplied local images; CAD physical fit and printability still need a real print review; YOLO/Hailo needs private vendor packages and a Hailo-8 device. Robotics is configured for the official Isaac Lab 3.0 container and NVIDIA GPU path; use the reproducible setup and verification scripts under `tasks/01_robotics_isaac/environment/` after accepting NVIDIA's terms. See [limitations](docs/reproducibility.md) before comparing results.

## Install and smoke test

Requires Python 3.12, [uv](https://docs.astral.sh/uv/), and a working Docker daemon. The default smoke image is pulled explicitly:

```bash
cd /home/michael/AI/LocalLLM/engineering-agent-bench
uv sync --dev
tasks/00_smoke_test/environment/setup.sh
uv run bench environment doctor
uv run bench tasks list
uv run bench tasks validate smoke
# Optional live Docker/image/dependency preflight:
uv run bench tasks validate smoke --check-environment
uv run bench run --model fake --task smoke --profile standard
```

The command prints a run ID. Its directory under `runs/` contains resolved configuration, provenance, workspace, snapshot and manifest, logs, metrics, evaluation, and an HTML report. Inspect or re-evaluate the unchanged snapshot:

```bash
uv run bench run inspect RUN_ID
uv run bench report RUN_ID
uv run bench evaluate RUN_ID
```

## Live dashboard

Start the loopback-only dashboard while a task or experiment is running:

```bash
uv run bench dashboard
```

Open `http://127.0.0.1:8765`. It polls run state, scores, verification gates,
token rate when reported by the agent adapter, tool failures, supervisor
reprompts, repeated-action loop alerts, CPU/RAM/GPU samples, and bounded agent,
terminal-tool, and supervisor JSONL traces. The dashboard reads run artifacts;
it does not alter task execution or expose a network-accessible service.

The dashboard home page is an experiment index. Select an experiment to open
`/experiments/<experiment-id>`; that page polls only the runs recorded in the
selected experiment manifest, so separate benchmark sets never mix together.

For a Windows/WSL browser or trusted LAN, use a background server and forward
its port with the existing Windows helper:

```bash
uv run bench dashboard --allow-lan -b --port 8765
powershell.exe -ExecutionPolicy Bypass -File ../scripts/backend/backend-lan.ps1
```

Open `http://localhost:8765` from Windows. Do not expose this monitoring port
beyond a trusted LAN: it displays task prompts, logs, and run artifacts.

Every run copies the selected task's tracked `starter/` tree into its own
`runs/<run-id>/workspace/`. Agents edit only that copy; a later run starts
from a new copy, and the tracked starter stays unchanged. Each engineering
task starter includes a mandatory environment guide, Dockerfile, setup and verification
scripts, and dependency/base-image locks. The agent must run its setup scripts
before the task implementation; the environment is a hard-gated criterion.
Each task YAML also declares `snapshot_excludes` for disposable caches,
virtual environments, and large input datasets. Those files remain available
to the agent during its run but are omitted from the saved submission snapshot;
explicit deliverables under `artifacts/` and `reports/` remain available to the evaluator.

The smoke agent is scripted. Its score validates the harness workflow, not a model's ability. Individual task workspaces and SQLite metadata have owner-only permissions. Do not put credentials in prompts, task files, command strings, endpoint URLs, or output: known API-key values are redacted from structured and streamed command logs, but arbitrary secrets cannot be guaranteed redacted.

## Experiments

```bash
uv run bench experiment run configs/experiments/smoke.yaml
uv run bench experiment status EXPERIMENT_ID
uv run bench compare --experiment EXPERIMENT_ID
uv run bench report EXPERIMENT_ID --experiment
uv run bench export --experiment EXPERIMENT_ID --format csv
uv run bench export --experiment EXPERIMENT_ID --format json
```

Experiments expand model/task/repetition/seed/context combinations. They run sequentially by default. `max_concurrent_runs` greater than one requires `allow_shared_hardware: true`; accelerator UUIDs and device paths are locked exclusively within the same output root. This is not hardware-wide coordination across different output roots or machines. `bench run list`, `bench run cancel RUN_ID`, and `bench experiment cancel EXPERIMENT_ID` provide status and cancellation. A cancelled or interrupted batch can be restarted with `bench experiment resume EXPERIMENT_ID`; a conversation is never resumed. OpenAI-compatible requests check cancellation while in flight; custom model plugins must implement their own cancellation. An interrupted run is recorded as infrastructure failure on the next run using the same result root.

For a complete Qwen4 Heretic walkthrough, including the checked-in model and
five-task experiment YAML, see [benchmarking a model](docs/benchmarking.md).

## Models and agents

Copy `configs/models/openai_example.yaml` to a new name and set its endpoint and model. The endpoint is the base OpenAI-compatible URL ending in `/v1`. `api_key_env` names an environment variable; the key is used only for the model HTTP request and is not passed to task containers. `bench models validate NAME` validates configuration; `--connect` additionally calls `/models` when the server supports it. The adapter supports non-streaming and OpenAI-style streaming tool calls, optional deterministic retries, and explicitly declared `seed`/`top_k` capabilities. A server must report prompt and completion token usage for budget tracking. Unsupported settings are rejected. No real server has been certified against this implementation; test each server and model's tool-call format and capabilities.

The native agent has workspace file tools, command execution, and background-process tools. `--agent external_example --profile productivity` invokes the configured external command in the selected environment. Supply an image containing the desired agent and modify the configuration. External agents receive `BENCH_MODEL`, `BENCH_ENDPOINT` when configured, and `BENCH_SEED` when supplied. Authentication is not forwarded. External agent token counts and internal tool calls are unavailable, so capability-mode runs are rejected. Results across different agent harnesses are not directly comparable.

## Isolation and security

Docker runs use a disk-backed private volume for `/workspace`, a non-root UID, read-only container root, dropped capabilities, no-new-privileges, CPU and memory limits, and no network by default. Each task's `pids_limit` is configurable in YAML (default 128) for tools such as Chromium that need additional worker threads. The harness checks the configured logical workspace disk budget while commands run and before each model request, then rejects over-budget submission snapshots. This avoids keeping large datasets in guest RAM; it is a tool-boundary budget, not a filesystem-enforced quota. Container scratch remains a separately size-limited tmpfs. No Docker socket is mounted. Task authors can explicitly permit networking, devices, GPUs, and read-only dataset mounts; these choices widen access. Agent containers are removed before snapshotting. The smoke verifier runs submitted Python in separate network-disabled containers with a read-only submission; expected outputs and verifier files stay on the host. Docker shares the host kernel: use a hardened VM or other stronger boundary for hostile workloads. Docker daemon access itself is privileged.

`--backend local` runs commands and the smoke evaluator with the user's host permissions and network access. It is **only for trusted workloads** and cannot protect private evaluators or other files. File-tool path checks alone do not constrain shell commands. The Docker workspace budget does not include container scratch, snapshots, monitoring files, and reports in one total disk quota. The local backend has no workspace budget enforcement. Vendor simulators and accelerator passthrough increase the trusted computing base; use only environments whose licenses and hardware you control. Review [architecture](docs/architecture.md) and [reproducibility and limitations](docs/reproducibility.md).

## Development checks

```bash
uv run pytest -q
ENGBENCH_DOCKER_TESTS=1 uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src
```

See [benchmarking a model](docs/benchmarking.md), [supervision and reprompting](docs/supervision.md), [task authoring](docs/task_authoring.md), [model adapters](docs/model_adapters.md), [agent adapters](docs/agent_adapters.md), [evaluation](docs/evaluation.md), [reproducible environments](docs/environments.md), and [task sources](TASK_SOURCES.md).

To use a host-authenticated Codex CLI as an external agent, run `codex login`
once and use `scripts/run_codex_task.sh TASK_ID` or
`scripts/run_codex_experiment.sh`. See [the Codex agent guide](docs/codex_agent.md).

Prepare the task images with the checked-in [environment setup guide](docs/environments.md). Images and private vendor packages stay outside Git; every downloadable base image is pinned and each setup has a shell script.
