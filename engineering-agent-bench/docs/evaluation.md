---
noteId: "fa2591f0f04211f183918954e5cd901b"
tags: []

---

# Independent evaluation

After the agent stops, the harness snapshots the workspace, records a file
manifest, and evaluates that saved submission. `bench evaluate RUN_ID`
re-evaluates the same snapshot after verifying the manifest; it does not rerun
the agent. The agent's final message and its own checklist claims do not set
the result. The evaluator returns criterion-level statuses, evidence, and
measurements, then the harness applies the task's YAML rubric.

## Built-in task evaluators

The five engineering tasks have independent evaluators in
`src/engineering_bench/task_evaluators/`:

- **Robotics/Isaac Lab:** checks geometry contracts, project/configuration
  structure, public tests, reproducibility records, and evaluation reports.
  Simulator smoke and held-out policy performance are only credited after
  execution in the configured Isaac Lab environment.
- **Parametric CAD:** parses submitted STL meshes and checks finiteness,
  watertightness, volume, assembly bounds, and mounting-hole geometry; it also
  checks requested exports and reports. Slicer printability and physical fit
  remain unverified until there is corresponding review evidence.
- **YOLO26/Hailo:** runs hidden data-contract checks and audits split manifests,
  configuration, metrics, benchmarks, and artifact formats. A report or HEF
  file alone does not prove that training ran or that a Hailo-8 executed it.
- **Multi-file debugging:** runs hidden deterministic regressions in a Python
  worker, then checks for submitted regression tests and a repair report.
- **Factory game:** checks deterministic simulation and project contracts,
  then launches the built app in offline Chromium for navigation, grid,
  responsive viewport, and browser-error smoke checks. This does not verify a
  complete production chain, gameplay scenario, or visual quality; those
  criteria require separate review.

The smoke task also has a built-in verifier. In Docker mode it sends inputs to
generic workers in separate containers while expected answers and verifier
source stay on the host. In local mode, submitted code runs with host
permissions, so use that evaluator only with trusted submissions.

## Scores, coverage, and gates

`scoring.Criterion` validates awarded points and records one of `pass`,
`partial`, `fail`, `unverified`, or `blocked`. For each criterion, the evaluator
returns its declared ID, status/points, evidence, and measurements. If a task
has `scoring_rubric`, the harness requires an exact match with its criterion
IDs, applies the YAML weights and hard-gate flags, and computes a normalized
score. See [`benchmarking.md`](benchmarking.md) for the score formula and each
task's gate list.

`unverified` and `blocked` criteria receive zero points but are excluded from
the score denominator. The score is therefore accompanied by
`verification_coverage`; a high score with low coverage is not a complete
result. A partial or failed hard gate appears in `failed_gates`; an unverified
or blocked hard gate appears in `unverified_gates`. Either makes
`acceptance_passed` false regardless of the numeric score. Read the individual
criterion statuses and evidence before comparing runs.

## Trust and failure boundaries

Evaluation worker failures, timeouts, and cleanup errors must be distinguished
from model quality. A submission that violates a task contract can fail its
criterion; Docker daemon failure or inability to start the evaluator is an
infrastructure failure. Specialized evaluators and task contracts are not a
universal sandbox for arbitrary code. Docker worker tasks use resource limits
and read-only submission mounts, but containers share the host kernel. Local
evaluation executes with host permissions. Keep private evaluator inputs out
of public task files and review release artifacts; the source distribution
allowlist omits `private_evaluation/` and `runs/`.

Task authors may register a trusted evaluator in the
`engineering_bench.evaluators` Python entry-point group. It receives
`(task, snapshot, run_directory)` and returns a result object. A plugin runs on
the host and is trusted infrastructure; the plugin author is responsible for
isolating untrusted submitted code, protecting hidden tests and secrets,
bounding output, and cleaning up processes. Installing a plugin alone does
not provide those protections.
