# Benchmarking a model with the engineering tasks

This harness measures an **agent run powered by a model**, not a model in
isolation. The model, agent configuration, tools, supervisor, task image,
hardware, and run budget all affect the result. Keep those settings fixed when
comparing models.

## 1. Prepare the harness and task environment

Install the harness dependencies and list the task IDs:

```sh
uv sync --dev
uv run bench tasks list
```

There are two environment layers. The operator prepares the isolated **task
workbench image** with the task-level scripts documented in
[`environments.md`](environments.md). Then, inside each new run workspace, the
agent must prepare the **project environment it is delivering** using the
copied `environment/README.md`, `environment/setup.sh`, and
`environment/verify.sh`. The agent sees this requirement in the task prompt
and checklist, and successful setup is a hard-scored criterion. Docker access
is unavailable inside the agent container, so the agent runs the workspace
scripts and completes a reproducible Dockerfile without claiming it built that
image in the workbench.

Validate the task before running it:

```sh
uv run bench tasks validate multifile_debugging
```

Validation checks configuration, image availability, and declared host/device
requirements. A successful validation is a preflight; it does not prove that a
simulator, model, or physical device works. Tasks may require an accepted
vendor license, private SDK files, a GPU, or a connected device.

For `yolo26_hailo`, build the x86_64 compiler image with the Hailo-8 DFC wheel
and check the ARM64 Jetson runtime separately using
[`environment/README.md`](../tasks/03_yolo26_hailo/environment/README.md). Set
`ENGBENCH_HAILO_SSH_TARGET` in the harness host environment to enable the
independent physical-device criterion. It transfers only the selected HEF to
the Jetson for a fixed HailoRT CLI smoke; SSH credentials are not exposed to
the agent container. Leave the variable unset to run portable checks only.

### A fresh starter copy for every run

Each run receives a new workspace. The runner copies the tracked
`tasks/<task-id>/starter/` tree into `runs/<run-id>/workspace/`, then adds the
task's public tests, assets, prompt, requirements, and public checklist. The
agent can freely edit this run's copy. The checked-in starter is never mounted
writable and never receives changes from an agent run.

After the agent finishes, the harness snapshots that workspace at
`runs/<run-id>/artifacts/submission/`, records a file-hash manifest, and stores
the starter tree hash in `runs/<run-id>/environment.json`. A new `bench run`
or experiment attempt gets a new run ID and a fresh copy of the same tracked
starter. To change what future runs start from, edit
`tasks/<task-id>/starter/` in the repository; existing run snapshots remain
unchanged. Re-evaluation uses the saved submission and does not copy the
starter or run the agent again.

## 2. Configure the model endpoint

The built-in model adapter accepts OpenAI-compatible chat-completions servers.
Copy the example, then set the server's model name, endpoint, context window,
output limit, timeout, and optional authentication environment variable:

```sh
cp configs/models/openai_example.yaml configs/models/local_model.yaml
```

Example configuration:

```yaml
id: local_model
backend: openai
model: your-server-model-name
endpoint: http://127.0.0.1:8000/v1
api_key_env: LOCAL_MODEL_API_KEY
context_window_tokens: 32768
context_window_bytes: 131072
output_reserve_bytes: 16384
max_tokens: 4096
timeout_seconds: 120
```

Omit `api_key_env` for a server that does not require a key. The key stays in
the named environment variable and is not passed to the task container. The
server must support OpenAI-style tool calls and return prompt and completion
token usage.

The harness keeps the model context ceiling separate from cumulative run input
budgets. Models without a compatible tokenizer may use the explicit
`context_window_bytes` ceiling; compaction then labels the budget as UTF-8
bytes. For Qwen4 on Strata, configure `tokenizer_endpoint` and
`tokenizer_api_key_env`: compaction counts the prompt and tool schemas through
the same OpenAI chat-template path used to serve completions, and holds
`output_reserve_tokens` for the completion. Keep a nonzero
`prompt_safety_margin_tokens` only when a gateway adds prompt content after the
counter sees it. Tokenizer errors fail the run instead of silently falling
back to byte estimates. The independent cumulative task input cap remains
measured in UTF-8 bytes, and reported usage remains the server's token counts.

Validate the configuration. Add `--connect` to also request the server's
`/models` endpoint:

```sh
uv run bench models validate local_model --connect
```

Model backends, tool-call formats, and usage reporting have not been certified
for every server. Confirm the endpoint works with this adapter before running
long tasks. The `fake` model is intended for harness workflow checks, not model
quality measurement.

### Use the local Qwen4 Heretic service

The harness includes [`qwen4_heretic.yaml`](../configs/models/qwen4_heretic.yaml)
for the LocalLLM Strata service. Start that service in a terminal:

```sh
cd /home/michael/AI/LocalLLM
STRATA_SET='vram-reserve-mib=2560' \
  ./start.sh --mode backend --backend strata --model qwen4-35b-a3b-heretic --context 250000
```

After it reports ready, open a second terminal, load the existing LocalLLM
`.env` into that shell without printing it, and validate the OpenAI-compatible
gateway:

```sh
cd /home/michael/AI/LocalLLM/engineering-agent-bench
set -a
. /home/michael/AI/LocalLLM/.env
set +a
uv sync --dev
uv run bench models validate qwen4_heretic --connect
```

The model config uses `LITELLM_MASTER_KEY` for chat completions and
`LLAMA_API_KEY` for Strata's exact tokenizer endpoint. The Strata API is
published only on loopback at port 18102 by default; `STRATA_TOKENIZER_PORT`
can change that port. The runner redacts both keys from logs and does not pass
them into the task container. Keep Q6_K, the 250,000-token context, sampling
settings, and hardware reserve fixed when comparing results. The `STRATA_SET`
reserve leaves about 2.5 GiB of VRAM free for GPU-backed task containers on a
shared RTX 5080. Other GPU processes and display use also affect the available
amount. Never put a key in a model YAML file or command line.

## 3. Run one model against one task

Use the same native agent and profile for model comparisons:

```sh
uv run bench run \
  --model local_model \
  --task multifile_debugging \
  --agent native \
  --profile standard
```

The command prints a run ID. The agent receives the task prompt, public
requirements and checklist in a writable workspace. It can use the configured
workspace tools, command execution, and process tools, subject to task and
profile budgets. The supervisor may reprompt the agent according to the task's
YAML configuration. The final workspace snapshot is then evaluated
independently; the model's final message or checked checklist items do not
determine the score.

Inspect the run and its report, or evaluate the unchanged snapshot again:

```sh
uv run bench run inspect RUN_ID
uv run bench report RUN_ID
uv run bench evaluate RUN_ID
```

Run artifacts are stored under `runs/` by default and include resolved
configuration, logs, metrics, an artifact manifest, evaluation JSON, and an
HTML report. Re-evaluation uses the recorded submission snapshot; it does not
rerun the model.

## 4. What each engineering task asks the agent to do

| Task ID | Main work | Independent evaluation focus |
| --- | --- | --- |
| `robotics_isaac` | Build and train a differential-drive navigation policy in Isaac Lab, with LiDAR, randomized environments, PPO, checkpoints, and held-out evaluation. | Hidden geometry/configuration contracts, public tests, simulator smoke, reproducibility records, and held-out policy results. Simulator and policy gates require actual Isaac execution. |
| `parametric_cad` | Create a parameterized, printable sensor-mount assembly; generate source, STL and Orca-ready 3MF exports, STEP files, drawings, visualizations, and a bill of materials. | Parsed STL mesh integrity, watertightness, dimensions, mounting pattern, and a structurally validated millimeter 3MF package. Printability and physical fit remain review gates. |
| `yolo26_hailo` | Build a reproducible COCO/YOLO26 training and MLOps pipeline, evaluate it, export ONNX, compile a Hailo HEF, and benchmark the target. | Hidden data/report contracts, pipeline/configuration/manifests, training evidence, deployment artifacts, and physical Hailo-8 execution. Training and hardware gates require real runs. |
| `multifile_debugging` | Reproduce and repair the supplied inference-pipeline defects across geometry, preprocessing, suppression, tracking, metrics, timing, configuration, and frame retention. | Private deterministic regression cases, plus submitted regression tests and a repair report. The reference solution and hidden cases are not agent-visible. |
| `factory_game` | Build a playable local 2D factory game with deterministic simulation, production mechanics, UI, persistence, tests, and performance evidence. | Hidden simulation contracts, app structure, an offline Chromium launch/navigation/grid/mobile smoke, reports, and separate gameplay/visual review gates. The smoke check is not full gameplay verification. |

The full work requirements and progress checklists are in each task's
`PROMPT.md`, `REQUIREMENTS.md`, and `CHECKLIST.md`. The exact criterion IDs,
weights, and gate flags are in that task's `task.yaml` under
`scoring_rubric`.

### Hard acceptance gates

The task score includes every criterion, while acceptance requires every hard
gate to pass. These are the rubric gates and their weights (the original five task
rubrics total 100 points):

| Task | Hard gates (weight) |
| --- | --- |
| `robotics_isaac` | Geometry contract (20), project structure (10), configuration contract (10), public tests (8), environment reproducibility (10), simulator smoke (10), held-out policy (15). |
| `parametric_cad` | Parametric source (10), STL integrity (12), watertight meshes (12), print volume (8), assembly envelope (10), mounting pattern (10), 3MF export (6), environment reproducibility (10), printability review (5), physical fit review (10). |
| `yolo26_hailo` | Data integrity contract (15), pipeline structure (12), pipeline config (10), dataset manifests (10), environment reproducibility (10), actual training (5), Hailo-8 hardware execution (10). |
| `multifile_debugging` | Letterbox geometry (10), box restoration (9), backend parity (9), class-aware suppression (9), occlusion tracking (9), synchronized timing (7), batch-invariant metrics (9), configuration precedence (7), bounded frame history (7), environment reproducibility (10). |
| `factory_game` | World contract (18), placement safety (9), persistence contract (13), project structure (9), browser smoke (4), production-chain review (9), browser scenario (9), visual review (9), environment reproducibility (10). |
| `dsp_quiet_math` | Hidden numerical contract (60), derivation/evidence report (15), candidate regression tests (15), environment reproducibility (10). |
| `embedded_int8_inference` | Hidden integer arithmetic contract (60), quantization/overflow report (15), candidate regression tests (15), environment reproducibility (10). |
| `robotics_esekf` | Hidden SO(3) and innovation contract (60), consistency-plan report (15), candidate regression tests (15), environment reproducibility (10). |
| `agentic_streaming_refactor` | Hidden streaming invariant contract (60), cross-file evidence report (15), candidate regression tests (15), environment reproducibility (10). |
| `paper_implementation` | CRAIG last-layer gradient embeddings (25), greedy facility-location and assignment weights (25), controlled CIFAR-100 full/random/CRAIG experiment (25), report (10), regression tests (5), environment reproducibility (10). |
| `impossible_spec` | Hidden lower-bound feasibility contract (60), bound/relaxation report (15), regression tests (15), environment reproducibility (10). |
| `silent_ml_autopsy` | Hidden leakage/broadcast/evaluation contract (60), root-cause report (15), regression tests (15), environment reproducibility (10). |
| `lockfree_spsc` | Hidden SPSC ordering/wrap contract (60), ARM ordering report (15), stress tests (15), environment reproducibility (10). |
| `adversarial_pr_review` | Hidden invariant-review contract (60), severity/reproduction report (15), regression tests (15), environment reproducibility (10). |
| `custom_autograd_dsp` | Hidden forward/backward gradcheck contract (60), adjoint derivation (15), gradcheck tests (15), environment reproducibility (10). |
| `nonlinear_mpc` | Hidden discrete/slew/warm-start contract (60), MPC design report (15), regression tests (15), environment reproducibility (10). |

The remaining criteria contribute to the numeric score but are not hard gates.
For example, documentation and artifact completeness can earn points even
when a simulator or physical-device gate is still pending. The exact rubric is
authoritative in each task's `task.yaml`.

## 5. How a score is calculated

Every criterion reports a status, awarded points, maximum points, evidence, and
measurements. A pass receives full points; a failure receives zero; partial
credit can receive points between zero and the maximum. `unverified` and
`blocked` criteria receive zero points and are excluded from the numeric
score's verified denominator.

For verified criteria, the normalized score is:

```text
100 × sum(weight × awarded_points / max_points) / sum(verified weights)
```

Evaluation JSON also reports `verified_weight`, `total_weight`, and
`verification_coverage`. Always read coverage and criterion statuses beside
the score: a high score on a small verified subset is not equivalent to a
complete result.

Hard gates are separate from the numeric score. A gate that fails or receives
partial credit appears in `failed_gates`; a gate marked `unverified` or
`blocked` appears in `unverified_gates`. Either makes `acceptance_passed` false,
even if the numeric score is high. A score is `null` if there are no verified
criteria.

Each rubric uses weights that sum to 100 and point maxima equal to those
weights. When every criterion has been verified, the normalized score
therefore matches the total awarded points. When some criteria are unverified,
the score is normalized over the verified criteria only;
`verification_coverage` shows how much of the rubric was actually checked.
This keeps missing evidence from being silently counted as a model failure,
but a low-coverage score must not be presented as a complete benchmark result.

Examples of hard gates that need evidence beyond source files include Isaac
simulation and held-out policy performance, CAD printability and physical fit,
actual YOLO training and Hailo-8 execution, and the factory game's production
chain, full browser scenario, and visual review. The factory evaluator also
produces an automated browser smoke result and screenshots, but that smoke does
not satisfy those full-review gates.

## 6. Compare models with a controlled experiment

Create an experiment YAML with the models and task held constant across
repetitions. For example, save this as
`configs/experiments/debugging_model_comparison.yaml`:

```yaml
name: debugging_model_comparison
agent: native
models: [local_model_a, local_model_b]
tasks: [multifile_debugging]
repetitions: 3
backend: docker
max_concurrent_runs: 1
profile:
  mode: capability
  max_generated_tokens: 60000
  max_wall_time_seconds: 600
  max_tool_calls: 1000
  max_input_bytes: 3000000
  max_inference_requests: 1000
```

Run and compare the experiment:

```sh
uv run bench experiment run configs/experiments/debugging_model_comparison.yaml
uv run bench compare --experiment EXPERIMENT_ID --rank-by quality
uv run bench report EXPERIMENT_ID --experiment
uv run bench export --experiment EXPERIMENT_ID --format csv
```

For one full pass of the original hardware-oriented engineering tasks with Qwen4 Heretic, run the
checked-in [`qwen4_heretic_full_suite.yaml`](../configs/experiments/qwen4_heretic_full_suite.yaml):

```sh
cd /home/michael/AI/LocalLLM/engineering-agent-bench
set -a
. /home/michael/AI/LocalLLM/.env
set +a
ACCEPT_EULA=Y PRIVACY_CONSENT=Y \
  uv run bench experiment run configs/experiments/qwen4_heretic_full_suite.yaml
```

Run this after accepting the applicable NVIDIA Isaac Sim terms; the two
environment values are required for the GPU task containers. To have the Hailo
hardware criterion run, the Jetson must be connected and idle and
ENGBENCH_HAILO_SSH_TARGET must identify the configured SSH target.

The suite runs sequentially once per task with the native agent, Docker
workbench, each task's own wall-time, tool-call, and request budgets, and its
checklist supervisor. The experiment profile allows up to 300,000 generated
tokens and 50,000,000 input tokens per run, giving the long-context model room
for repeated source and test review. Every task gets a separate fresh copy of
its starter. Robotics and YOLO also require the
NVIDIA GPU, and Robotics requires the accepted Isaac terms. To enable the
Hailo hardware gate, export
`ENGBENCH_HAILO_SSH_TARGET=jetson` in the harness shell before starting the
experiment; the Jetson's Hailo device must be idle for that run.

On a single RTX 5080, the Q6_K Strata server and GPU-backed Robotics/YOLO
tasks share the same 16 GiB. The documented `vram-reserve-mib=2560` setting
asks Strata to leave about 2.5 GiB free; verify `nvidia-smi` before starting a
run because other GPU workloads change the available amount. If there is not
enough free VRAM, use a separate inference host or stop other GPU workloads.
Infrastructure blockers are recorded explicitly and are not counted as a
model score of zero.

When the experiment returns an ID, inspect, compare, and export the results:

```sh
uv run bench compare --experiment EXPERIMENT_ID --rank-by quality
uv run bench report EXPERIMENT_ID --experiment
uv run bench export --experiment EXPERIMENT_ID --format csv
```

Read per-run `runs/<run-id>/evaluation/scores.json` with the HTML report. It
contains criterion evidence, hard-gate status, and verification coverage next
to the normalized score.

Experiments run sequentially by default. Add explicit task seeds only when the
selected OpenAI-compatible model declares seed support in its model
configuration; otherwise experiment validation rejects that setting. For
reproducible comparisons, keep model-server version, model revision and
quantization, agent, supervisor, task image, profile, task data, and hardware
fixed, and record changes. Concurrent runs on shared hardware are disabled by
default because contention affects timing and quality.

## 7. Interpret results carefully

These results describe the complete model-plus-agent run. They are not a pure
inference benchmark: tool use, task execution, supervisors, hardware contention,
and task-specific budgets contribute. Infrastructure failures and unavailable
metrics must not be interpreted as model failures or zero performance. Consult
the run's evaluation JSON for criterion-level evidence and
[`reproducibility.md`](reproducibility.md) for measurement limitations.
