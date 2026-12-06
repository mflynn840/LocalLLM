# Architecture and trust boundary

```mermaid
flowchart LR
  CLI --> Batch[Batch coordinator and device locks]
  Batch --> Runner
  Runner --> Agent[Native or external agent]
  Agent --> Model[OpenAI-compatible or model plugin]
  Agent --> Registry[Validated tool registry]
  Registry --> Executor[Docker disk volume, trusted local, or executor plugin]
  Executor --> Snapshot[Hashed submission snapshot]
  Runner --> Monitor[Host and device monitors]
  Runner --> SQLite
  Snapshot --> Verifier[Host verifier and isolated worker]
  Verifier --> Scores
  Scores --> Report[Plotly and CSV report]
```

```mermaid
sequenceDiagram
  participant U as CLI
  participant R as Runner
  participant M as Model
  participant C as Task container
  participant E as Host verifier
  participant W as Evaluation container
  U->>R: Start run
  R->>R: Validate and prepare budgeted workspace
  loop Until final response, cancellation, or budget
    R->>M: Prompt and permitted tools
    M-->>R: Tool calls
    R->>C: Execute permitted tools
    C-->>R: Bounded, redacted output
  end
  R->>C: Stop managed containers
  R->>R: Snapshot and hash workspace
  R->>E: Evaluate snapshot
  E->>W: Generic worker and inputs, read-only snapshot
  W-->>E: Observed output
  E-->>R: Scores and gates
  R-->>U: Run ID and state
```

Docker task containers share a private disk-backed volume that persists between commands. The harness checks its logical size at command and model-request boundaries and rejects an over-budget submission snapshot. This keeps large task datasets off tmpfs and reduces guest-memory pressure; the workspace limit is enforced by the harness rather than the filesystem. Per-task `pids_limit` is configurable for workloads such as headless browsers. A separate keeper container maintains the volume between commands. Durable resource records allow a later run to clean up containers and volumes left by an interruption. After task containers stop, the submission is copied and hashed before evaluation. The smoke verifier keeps expected answers on the host and executes submitted Python in a separate, read-only, network-disabled container. Docker shares the host kernel and the host verifier and installed plugins are trusted. The local backend and local evaluator have host permissions and are only for trusted workloads.

Entrypoint groups are `engineering_bench.models`, `engineering_bench.executors`, `engineering_bench.monitors`, `engineering_bench.tools`, and `engineering_bench.evaluators`. Their interfaces are described by [interfaces.py](../src/engineering_bench/interfaces.py); plugins execute as trusted harness code and must be reviewed. The evaluator plugin is responsible for executing submissions in a suitable restricted environment and not exposing hidden evaluation logic or credentials.
