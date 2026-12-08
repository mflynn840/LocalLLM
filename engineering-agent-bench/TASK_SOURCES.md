# Task Sources and Freeze Policy

The original five engineering briefs were fully migrated into this repository's `tasks/` and `private_evaluation/` directories; the duplicate `task-benchmark/` source tree has been retired. Public task packs contain only the agent-facing prompt, requirements, design, checklist, starter project, and public tests. Independent evaluator behavior and answer material remain outside the agent workspace.

The suite now also includes DSP, embedded int8, manifold ES-EKF, agentic streaming, CRAIG/CIFAR-100, first-principles feasibility, silent ML autopsy, lock-free SPSC, adversarial review, analytical autograd, and nonlinear MPC tasks. Each task is versioned, declares a scoring rubric, and is designed to be run repeatedly under a fixed experiment configuration. Runtime-specific tasks use dedicated locally built images and keep their environment contract in the task package.

Do not mutate prompts, public tests, starter inputs, task versions, model settings, or evaluator version within an experiment. Create a new task version and experiment when any of those inputs change.
