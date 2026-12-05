# Benchmarking a model with the engineering tasks

This harness measures an **agent run powered by a model**, not a model in
isolation. The model, agent configuration, tools, supervisor, task image,
hardware, and run budget all affect the result. Keep those settings fixed when
comparing models.

## 1. Prepare the harness and task environment

Install the Python dependencies and list the task IDs:

```sh
uv sync --extra dev
uv run bench tasks list
```

Prepare the selected task image with its checked-in setup script. The commands,
vendor-package requirements, and license opt-ins are listed in
[`environments.md`](environments.md). Then validate the task before running it:

```sh
uv run bench tasks validate multifile_debugging
```

Validation checks configuration, image availability, and declared host/device
requirements. A successful validation is a preflight; it does not prove that a
simulator, model, or physical device works. Tasks may require an accepted
vendor license, private SDK files, a GPU, or a connected device.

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
context_window: 32768
max_tokens: 4096
timeout_seconds: 120
```

Omit `api_key_env` for a server that does not require a key. The key stays in
the named environment variable and is not passed to the task container. The
server must support OpenAI-style tool calls and return prompt and completion
token usage.

Validate the configuration. Add `--connect` to also request the server's
`/models` endpoint:

```sh
uv run bench models validate local_model --connect
```

Model backends, tool-call formats, and usage reporting have not been certified
for every server. Confirm the endpoint works with this adapter before running
long tasks. The `fake` model is intended for harness workflow checks, not model
quality measurement.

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
| `parametric_cad` | Create a parameterized, printable sensor-mount assembly; generate source, STL/STEP exports, drawings, visualizations, and a bill of materials. | Parsed mesh integrity, watertightness, dimensions, mounting pattern, and deliverables. Printability and physical fit remain review gates. |
| `yolo26_hailo` | Build a reproducible COCO/YOLO26 training and MLOps pipeline, evaluate it, export ONNX, compile a Hailo HEF, and benchmark the target. | Hidden data/report contracts, pipeline/configuration/manifests, training evidence, deployment artifacts, and physical Hailo-8 execution. Training and hardware gates require real runs. |
| `multifile_debugging` | Reproduce and repair the supplied inference-pipeline defects across geometry, preprocessing, suppression, tracking, metrics, timing, configuration, and frame retention. | Private deterministic regression cases, plus submitted regression tests and a repair report. The reference solution and hidden cases are not agent-visible. |
| `factory_game` | Build a playable local 2D factory game with deterministic simulation, production mechanics, UI, persistence, tests, and performance evidence. | Hidden simulation contracts, app structure, an offline Chromium launch/navigation/grid/mobile smoke, reports, and separate gameplay/visual review gates. The smoke check is not full gameplay verification. |

The full work requirements and progress checklists are in each task's
`PROMPT.md`, `REQUIREMENTS.md`, and `CHECKLIST.md`. The exact criterion IDs,
weights, and gate flags are in that task's `task.yaml` under
`scoring_rubric`.

### Hard acceptance gates

The task score includes every criterion, while acceptance requires every hard
gate to pass. These are the rubric gates and their weights (all five task
rubrics total 100 points):

| Task | Hard gates (weight) |
| --- | --- |
| `robotics_isaac` | Geometry contract (20), project structure (12), configuration contract (10), public tests (8), simulator smoke (10), held-out policy (15). |
| `parametric_cad` | Parametric source (10), STL integrity (12), watertight meshes (12), print volume (8), assembly envelope (10), mounting pattern (10), printability review (5), physical fit review (10). |
| `yolo26_hailo` | Data integrity contract (15), pipeline structure (12), pipeline config (10), dataset manifests (10), actual training (5), Hailo-8 hardware execution (10). |
| `multifile_debugging` | Letterbox geometry (12), box restoration (10), backend parity (10), class-aware suppression (10), occlusion tracking (10), synchronized timing (8), batch-invariant metrics (10), configuration precedence (8), bounded frame history (8). |
| `factory_game` | World contract (20), placement safety (10), persistence contract (15), project structure (10), browser smoke (5), production-chain review (10), browser scenario (10), visual review (10). |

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
  max_input_tokens: 600000
  max_inference_requests: 1000
```

Run and compare the experiment:

```sh
uv run bench experiment run configs/experiments/debugging_model_comparison.yaml
uv run bench compare --experiment EXPERIMENT_ID --rank-by quality
uv run bench report EXPERIMENT_ID --experiment
uv run bench export --experiment EXPERIMENT_ID --format csv
```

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
