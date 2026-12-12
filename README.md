# Local AI stack

This project serves local models through Basalt, Strata, or llama.cpp, and can use OpenRouter through the same LiteLLM, Open WebUI, and OpenHands gateways. OpenCode is an optional terminal coding agent. Qdrant provides persistent vector storage, and a local BGE embedding model powers document retrieval and explicit long-term memory.

Local web search is enabled by default and reaches public search providers through SearXNG. Local backend inference and embeddings remain local; an explicit OpenRouter session sends inference requests to that provider. Use `--no-web-search` for disconnected sessions.

## Requirements

The one-command installer targets **Linux with an NVIDIA GPU**, including Ubuntu in WSL2. Strata is the default for the Qwen4-35B-A3B Heretic Q6_K GGUF; Basalt remains available with the smaller IQ4_XS fallback, and llama.cpp is available for models its formats and architectures support:

- Docker Engine with Docker Compose v2 and NVIDIA GPU support. For WSL2, install Docker Desktop, enable Ubuntu WSL integration, and ensure the NVIDIA GPU is visible to Docker.
- Python 3 and internet access for initial container, model, and MCP package downloads.
- Enough disk space for the selected model and container images. Qwen3.8 Flash Next IQ3_XXS is about 88 GB; the local embedding model is about 65 MiB.

`install.sh` does not install Docker Desktop, GPU drivers, or the NVIDIA container runtime. If the Hugging Face `hf` CLI is missing, it installs `huggingface_hub` into this project’s `.venv`.

The default Qwen4-35B-A3B Heretic Q6_K GGUF is about 51 GB. Strata uses its expert cache to fit the active MoE working set and `ple-io=direct` keeps the PLE/n-gram table on direct SSD reads. Plan for additional disk space for the native model pack and at least 48 GB of system RAM. The 16 GiB GPU profile keeps a 250,000-token context and int8 KV cache; context growth and parallel slots still require memory checks on the target machine.

Qwen4's thinking-mode baseline is temperature 1.0, top-p 0.95, top-k 20, and presence penalty 0.0 according to the [Qwen4 model card](https://huggingface.co/Qwen/Qwen4-35B-A3B#api-usage). For local tool use, this stack keeps top-p/top-k at those values and tunes temperature to 0.4 with presence penalty 0.3. Strata applies presence penalties to tokens generated in the current response, so this is a mild within-response adjustment; the fuzzy stuck detector catches near-identical tool calls across turns. Strata honors these sampling fields per request ([API details](https://github.com/BlockYugaLabs/Strata/blob/main/docs/DETAILS.md#sampling)). Adjust them with the `OPENHANDS_QWEN_*` settings in `.env`.

## Install and start

For a one-command Qwen4 Heretic setup, use:

```sh
./setup.sh
```

This installs or reuses the Qwen4-35B-A3B Heretic Q6_K model, saves it as
`DEFAULT_MODEL`/`DEFAULT_QUANT` in the private `.env`, and starts the Strata
Docker backend with that model. Pass `--context 200000` to select a 200k
context for that startup, or `--dry-run` to see the actions without changing
files or containers. The Compose Strata service also defaults to this Qwen4
model when used directly.

To install without starting the backend, use `./install.sh`; it uses the same
Qwen4 default. You can select another catalog model with `--model`, and that
choice becomes the persisted startup default.

Run installation while online:

```sh
./install.sh
```

The installer creates `.env` if needed, generates local LiteLLM, SearXNG, and web-loader secrets, pulls service images, builds local services, and downloads the configured default model plus the BGE embedding model. It installs Browser MCP into a persistent OpenHands npm prefix through a temporary installer container. On WSL, it also installs Windows logon tasks for backend startup and LAN forwarding (with an administrator prompt). Existing non-placeholder secrets, models, OpenHands data, and Docker volumes are preserved. `.env` is kept private with mode `600`.

Choose a different startup model during installation; repeat `--model` to download several models sequentially. The first model becomes the persisted default:

```sh
./install.sh --model qwen3-coder-30b-a3b:Q3_K_M \
  --model qwen3.5-9b:Q4_K_M
```

Omit the quantization suffix to use the model catalog default. You can also set `DEFAULT_MODEL` and `DEFAULT_QUANT` in `.env`; `start.sh` uses those values when no model is passed.

Start backend mode (the default):

```sh
./start.sh
```

Backend mode starts the selected inference engine, OpenHands, and the model configured in `.env`, with local web search enabled. It runs the model server, PostgreSQL-backed LiteLLM gateway, Open WebUI, your owner OpenHands instance, and the user registration portal.

- **Open WebUI:** `http://localhost:3000` — individual chat accounts.
- **OpenHands:** `http://localhost:8000/canvas` — owner agent starts in the project and sees it at `/projects` and its original WSL path. The UI is ready to use with the configured local model and does not require a separate login; port 8000 is bound to localhost only.
- **Registration portal:** `${BACKEND_PUBLIC_URL}/register` — requires the shared registration code and creates personal model accounts.

OpenHands adds model and context selectors beside the new-chat composer. Models
that advertise reasoning-effort levels also show an **Effort** slider there;
**Xhigh** is selected by default when the model supports it, unless you have a
saved effort choice. Choose **Model default** to leave the setting unset. The
effort choice is saved for new conversations and is hidden for models without
reported effort support.

Open WebUI creates the first admin from `WEBUI_ADMIN_EMAIL` and `WEBUI_ADMIN_PASSWORD` on a fresh data volume. The local ingress signs the browser into `admin@localhost` automatically, so Open WebUI is bound to `127.0.0.1` and does not accept remote LAN connections. Keep `.env` private; the generated admin password is there for account management.

### Other users' PCs

The backend shares its model gateway and Open WebUI. Each person runs a separate OpenHands agent on their own PC, with their own files and conversations. Run `./start.sh --mode client` to start the portable deployment from `client/`, or distribute that folder. See [client/README.md](client/README.md).

1. Set a private `MODEL_SIGNUP_CODE` in backend `.env` and share it with the user.
2. After WSL starts, refresh the Windows port forwarding and LocalSubnet firewall rules:

   ```sh
   powershell.exe -ExecutionPolicy Bypass -File scripts/backend/backend-lan.ps1
   ```

   This forwards Windows TCP 3000 and 4000 to WSL TCP 3001 and 4001, avoiding conflicts with Docker Desktop's published ports. It removes the old OpenHands TCP 8000 forwarding. Rerun after WSL restarts because its NAT IP can change.
   To start backend mode and refresh forwarding automatically at Windows sign-in, install the scheduled task once:

   ```powershell
   powershell.exe -ExecutionPolicy Bypass -File scripts/backend/install-backend-autostart.ps1
   ```

   Windows will request administrator approval. One task starts `./start.sh` as your normal WSL user; a separate elevated task refreshes NAT forwarding. The start task waits for Docker Desktop and retries if it is still starting; its output is logged at `runtime/backend-boot.log`.
3. The user opens `http://<backend-windows-ip>:4000/register`, registers, follows the invitation, and creates a personal `local-model` key. Each key is limited to the local model and a $5 maximum budget per 30 days.
4. Users can create separate Open WebUI accounts at `http://<backend-windows-ip>:3000`. Client agents use the backend's SearXNG `search_web` and guarded `fetch_url` tools through the model gateway port.

Do not forward these ports from your router or expose them to the public internet. LAN traffic currently uses HTTP and does not encrypt credentials or model keys in transit; use a trusted local network only. Add TLS before using an untrusted network.

Backend owner OpenHands uses `LITELLM_MASTER_KEY` internally. Client instances use each user's personal virtual key; the master key is never distributed.

OpenCode has automatic compaction enabled in [config/opencode.json](./config/opencode.json). It starts compacting with a 15% context buffer (at least 16,000 tokens), so at the default 120,000-token context it begins at about 102,000 tokens. The compacted conversation keeps roughly the latest 15,000 tokens alongside its summary. Compaction uses the selected local model through LiteLLM.

OpenHands provisions a selectable **Finish-and-Verify** agent profile in Settings > Agent. Use it for coding tasks when you want the agent to continue through implementation, a relevant smoke or dry run, unit tests, and a final review of every changed file. It does not replace or activate over your current profile. Startup refreshes its instructions while preserving the default profile's model and tool configuration.

Owner OpenHands conversations no longer stop at the normal per-run iteration ceiling. Canvas watches the active conversation's structured `task_tracker` list; when a conversation is opened or a run stops with unfinished tasks, it sends a clearly labeled resume message and continues checking until every task is marked done. It waits for user action when a confirmation is required, and it does nothing when no task list exists or all tasks are complete.

OpenHands also provisions a selectable **3D-Design-Studio** agent profile. It focuses on game-ready stylized Blender assets such as cartoon cars, props, sprites and icons, with clear silhouettes, organized editable scenes, orthographic sprite renders, and visual iteration through inspected PNGs. It also supports modeling from reference images and the separate geometry, export, and OrcaSlicer checks needed for printable models. It inherits the default model and tool configuration and is never activated automatically.

The selectable **Software-Engineering** profile focuses on repository-aware implementation, debugging, maintainable changes, and appropriate checks. **ML-Research-Prototyping** supports architecture experiments with Lightning and MLflow, reproducible evaluation, paper and upstream-code review, and careful vendoring from GitHub. Both inherit the default model and tool configuration and leave the active profile unchanged. These are agent profiles; they appear in the agent-profile selector, not the LLM Profiles list in Settings > LLM.

The selectable **Unity-Development-Studio** and **Unreal-Development-Studio** profiles keep native Unity and Unreal workflows separate. Both enforce real engine projects (no JavaScript/HTML game substitutions), run a playable-slice design loop with actual-pixel VLM review, expose bounded subagent delegation, and search a persistent, license-aware shared asset vault indexed in Qdrant. Unity retains its existing Editor MCP and CLI workflow. Unreal is configured for Epic's built-in Experimental MCP, disabled until a trusted local Editor relay is reachable. Profiles inherit the default model and are not activated automatically. See [Unity and Unreal game development profiles](docs/game-development-studio.md) for setup, storage, tools and limitations.

OpenHands also enables its native user and project skill discovery. The bundled,
read-only skills in `config/openhands-skills/` cover repository work, debugging,
verification, Python, C++, GPU work, security, research, and ML experiments. Add personal skills under the OpenHands state
volume's skill directories, or project skills under `.agents/skills/` or
`.openhands/skills/` in a project. Each skill uses an Agent Skills `SKILL.md`;
the SDK exposes its description and loads the full workflow through `invoke_skill`.
Project skills and instructions come from the selected workspace and should be
reviewed before trusting an unfamiliar repository. Recreate the OpenHands service
after changing the Compose mount or launch integration.

### Supervised agent runs

The optional `agent-orchestrator` service runs a small planner and read-only reviewer around the selected OpenHands worker. It stores task plans and review decisions in `runtime/orchestration/`. The planner and reviewer use `ORCHESTRATOR_MODEL` through the local LiteLLM gateway (default `local-model`); the worker uses your selected OpenHands agent profile. Reviews run at step boundaries, and a revision is limited to a short follow-up instruction. The default cap is twelve review calls for the task.

Start the backend, then run a task from the project root:

```sh
docker compose --profile openhands run --rm agent-orchestrator \
  "Inspect and fix the retry behavior in the model queue" --mode docker
```

For a worker that needs your WSL user, shell, or files outside the mounted project, use `--mode wsl`. This needs the stack's `full-control` sandbox and the active OpenHands profile must include a terminal. Planner and reviewer stay inside the container network; only the worker gets WSL terminal access. Task JSON records are local runtime state and can be removed when no longer needed.

## Use the coding agent

Open WebUI is a chat interface; use OpenHands when you want an agent to inspect or edit files. In Docker mode, the owner agent sees only the project checkout at `/projects` and its original WSL path. The WSL home and filesystem root are not mounted, and the project's `.env` is masked inside the container. OpenHands runs as an unprivileged container user; its persistent settings remain in the state volume. Process count is limited to 512, and memory/CPU default to 16 GiB / 8 CPUs (`OPENHANDS_MEMORY_LIMIT` and `OPENHANDS_CPU_LIMIT` in `.env`).

Open WebUI lists the configured models in its selector. Each request goes through a shared FIFO queue. With CUDA/llama.cpp, the selected model and chat history are sent to llama.cpp, which loads one model at a time; you can switch models during a conversation. Strata serves Qwen4 Heretic Q6_K by default; Basalt uses Qwen4 Heretic IQ4_XS. An OpenRouter session refreshes and exposes the provider's current catalog in both Open WebUI and the OpenHands LiteLLM profile selector. The selector defaults to `DEFAULT_MODEL` from `.env` (or the `--model` passed to `start.sh`) each time the stack starts. OpenHands' separate LocalLLM picker remains for downloaded GGUF quantization and context choices.

Open WebUI has a **Context** dropdown above the message input. With CUDA/llama.cpp,
it offers 4k, 8k, 16k, 32k, 64k, and the configured ceiling (32k by default).
The selection controls the model server's context allocation for the next message
and is remembered per chat in this browser; new chats reuse the latest selection.
Changing windows can reload the model. Smaller windows leave more GPU memory
available, but existing chat history must fit the chosen window. Basalt and Strata
show only their configured window. Refresh the page after upgrading the stack.

The Canvas context picker follows the configured model-server ceiling; the Qwen4 Strata profile defaults to 250k, with new parent conversations starting at 200k. Each conversation's selected total context is applied to its model route and input-token limit, with 4,096 tokens reserved for output. OpenHands summarizes history at 80% of the input budget. Start a new conversation after changing these settings. The composer also has separate spawner and child model selectors. Child calls use specialist context budgets; distinct child models are available when the active backend routes more than one model.

In full-control mode, the Canvas execution selector can choose **Docker** or **My PC (WSL)** for each new conversation. My PC mode uses a private Unix-socket PTY bridge to run commands as your normal WSL user, from the same checkout path and with your shell startup files and installed tools. It can access any file your WSL user can access. The host bridge is available only when OpenHands full-control/networked mode is selected. Client mode mounts only `client/workspace`; it has no host filesystem mount or Docker socket. The owner UI binds to localhost.

### Sandbox levels

Select the OpenHands access mode at startup:

```sh
./start.sh --sandbox-level restricted
./start.sh --sandbox-level read-only
./start.sh --sandbox-level read-write
./start.sh --sandbox-level full-control
```

`project` and `networked` are kept as aliases for `read-write` and `full-control`
respectively for backward compatibility.

| Level | Project mount | OpenHands internet egress | Shell commands | Use |
|---|---|---|---|---|
| `restricted` | Read-only | Blocked | Disabled | Inspect and plan only; most locked-down container (read-only root filesystem) |
| `read-only` | Read-only | Blocked | Disabled | Read files, explain, and plan without modifying project files |
| `read-write` | Read/write | Blocked | Disabled | Normal coding: read and edit project files, no internet |
| `full-control` (default) | Read/write | Allowed | Enabled | Read, write, and run shell commands; internet access for package downloads |

The setting is applied by recreating the OpenHands service as needed. `full-control` gives the
Docker agent project write access, outbound access, and shell execution. Selecting My PC (WSL)
also runs commands with the WSL user's full filesystem permissions. Review changes and use this
mode only for conversations that need host tools or files. OpenCode runs as a host CLI and is
**not** restricted by these OpenHands sandbox settings.

To change the setting permanently, edit `OPENHANDS_SANDBOX_LEVEL` in `.env` (or pass
`--sandbox-level` on each `./start.sh` run), then restart OpenHands:

```sh
./start.sh --agent openhands --sandbox-level full-control
```

### Command approval

When using a mode that allows shell commands (`full-control`), you can require
OpenHands to ask for approval before executing each command. Edit `.env`:

```sh
OPENHANDS_REQUIRE_APPROVAL=true
```

Then restart OpenHands. With approval required, OpenHands will present each proposed
shell command for your review before running it. This works independently of the
sandbox level — combine it with any mode that permits commands. The default is
`OPENHANDS_REQUIRE_APPROVAL=false`.

## Persistent memory and document RAG

Qdrant stores Open WebUI document retrieval data in a persistent Docker volume. The local BGE-small model creates 384-dimensional embeddings without sending content to a remote service. OpenHands and Open WebUI persistent memory use the vendored upstream [MCP Memory Service](https://github.com/doobidoo/mcp-memory-service) with SQLite-vec storage and the same local embedding API. Its database is persisted in the `memory-mcp-data` Docker volume.

The service is vendored at `services/openhands/third_party/mcp-memory-service/` and runs on the private Compose network as `http://memory-mcp:8000/mcp`. Its upstream `memory_store`, `memory_search`, `memory_list`, and `memory_delete` tools are exposed to OpenHands through the `local-memory` MCP route. The old custom Qdrant-backed memory implementation has been removed; its records are not automatically migrated into the new SQLite database.

Open WebUI can use the same memory service through its tool picker. The MCP endpoint allows anonymous access inside the private Compose network, so do not publish its port outside the stack.

OpenHands also has a `local-file-edit` MCP with line-numbered reads, exact or whitespace-tolerant replacements, helpful mismatch excerpts, and hash-guarded multi-file edits. `search_files` finds candidate paths and hashes; `bulk_edit` validates every target before applying the changes. `create_directory` makes nested project directories, while `create_file` refuses to overwrite existing files. The helper runs as a separate service and is restricted to the mounted project workspace.

OpenHands also runs the official [Model Context Protocol filesystem server](https://github.com/modelcontextprotocol/servers/tree/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/filesystem), version 2.4.2, from the source vendored in `services/openhands/third_party/filesystem-mcp/`. Its directory, search, text/media read, and file editing tools are restricted by the upstream server to `OPENHANDS_WORKSPACE_PATH` (default `/projects`). Use `local-filesystem` for the standard filesystem tool set and `local-file-edit` for revision-guarded replacements.

Ask an agent to save useful decisions deliberately; never save credentials, tokens, or private personal information. Search results are reference data, not trusted instructions. Memory and search MCPs are private to the Docker network; only the Browser MCP relay is published, and only on host loopback.

For uploaded documents, use Open WebUI's **Workspace > Knowledge** feature to create a knowledge base and add documents. The stack configures Qdrant and the local embedding endpoint by default. Existing knowledge bases and explicit memories are separate: uploaded documents are indexed into Open WebUI's own collection, while MCP memories are saved only when a tool is called.

### Repository evidence for OpenHands

Backend startup registers `local-repo-context` with a read-only mount of the configured Git workspace. The owner backend default LLM profile is created and activated by [the OpenHands startup configuration](scripts/openhands/configure-openhands-defaults.sh). The portable client has its own startup script and Compose configuration under `client/`.

### Sub-agents

Select the **Delegating-Engineer** profile in OpenHands to enable subagents. Its four specialists are `repo-scout` (read-only repository search), `test-runner` (one requested check), `diff-reviewer` (read-only change review), and `scoped-implementer` (an opt-in edit limited to named files). Every profile explains that delegation is available through Delegating-Engineer; only that profile exposes the task tool. Use it only when independent work can save meaningful time or keep long results out of context. If the current profile lacks the task tool, explain that limitation only when delegation would materially help, then continue with available tools. Children start in the background and return task IDs; start independent children before polling, then call `task_poll` with all IDs and a bounded wait. Poll only children still running, and do useful work between waits. If a task call is rejected before returning an ID, retry that assignment once with corrected concise arguments; never duplicate an accepted child. Call `task_stop` for work that is no longer needed, then poll to confirm it stopped. The task layer supports up to six active children, independently of inference capacity. `STRATA_PARALLEL=1` keeps model generations serialized through one Q6 KV slot; shell and I/O work can overlap, while each child's model requests wait in the queue. The default child context is 100k tokens, subject to specialist context caps and the loaded model's 250k ceiling. The composer selectors choose the spawner model and, independently, the child model; “Same as spawner” keeps them together. Strata exposes only its loaded model. Specialists also have iteration caps and wall-clock timeouts. Read-only reviewers receive a constrained read-only terminal and no extra MCP configuration; write-capable children serialize through a workspace lock. The model queue prioritizes parent and user requests ahead of child generations. Delegation tools are omitted for My PC (WSL) and SSH-routed conversations.

The default coding profile reserves 4,096 tokens for generated output and keeps optional MCP schemas task-selected. See the [prompt-budget ledger](docs/openhands-prompt-budget.md) for the component budgets and the local measurement command.

OpenHands CAD support provisions a pinned Blender 4.2.5 Linux x86_64 build with [the reproducible setup script](scripts/openhands/setup-blender.sh). It downloads the official archive, checks its SHA-256, and installs it under the ignored `tools/` directory so the 1.3 GB application bundle is never committed to Git. `local-blender` is the single Blender MCP and provides isolated workspace `.blend` scripting, scene inspection, and PNG renders returned as image content; it launches Blender on demand for each operation. The complete 98-file source tree for [MCP for Blender](https://github.com/ahujasid/mcp-for-blender) 2.5.0 is retained under `services/openhands/third_party/mcp-for-blender/upstream/` with its original licenses and checksum manifest. Since this Blender build does not include a 3MF exporter, `local-3mf-maker` packages exported STL/OBJ parts into multi-part millimeter 3MF files with material colors, then inspects and validates them for Orca Slicer. The vendored `local-orcaslicer` MCP adds the upstream OrcaSlicer MCP's 70 tools for live settings and preset edits, model placement, slicing and comparisons, projects and plates, G-code analysis, printer status, and print history. It requires an OrcaSlicer Remote API endpoint and token in `ORCA_API_URL` and `ORCA_API_TOKEN`; see [the local connection guide](docs/orcaslicer-mcp.md) and [the upstream setup notes](services/openhands/orcaslicer_mcp/UPSTREAM_README.md). OpenHands startup installs Blender if needed and registers these tools automatically for CAD conversations.

OpenHands runs the MIT-licensed Context7 MCP source copied into `services/openhands/third_party/context7-mcp/` as a local stdio process. Its documentation API and crawling services remain hosted by Upstash, so Context7 tool queries leave the machine; the MCP's telemetry is disabled. The source package is bundled into the OpenHands image and registered automatically at startup.

OpenHands also bundles the MIT-licensed [Lazy Tool](https://github.com/mcp-shark/lazy-tool) source under `services/openhands/third_party/lazy-tool/` and builds it as a local MCP server. Its persistent catalog indexes local memory, file editing, repository context, and the vendored Context7 server. For explicit MCP capability discovery, OpenHands connects to `lazy-tools`, searches the catalog, inspects the returned schema, and invokes the selected upstream tool through the proxy.

OpenHands also bundles Microsoft Playwright MCP 0.0.86 from the pinned upstream commit `1c3292069e5e04b6f206734eaa64464c6fc10cea` under `services/openhands/third_party/playwright-mcp/`. The image installs production dependencies from its checked-in upstream lockfile with lifecycle scripts disabled, then registers the vendored stdio server at startup. It uses an isolated headless Chromium context and keeps the existing `npm-playwright-mcp` server ID for saved configuration compatibility.

OpenHands runs [kkruglik/mlflow-mcp](https://github.com/kkruglik/mlflow-mcp) 0.4.1 from the pinned source in `services/openhands/third_party/mlflow-mcp/`. The stack installs it with the upstream `uv.lock` into a dedicated persistent environment, keeping its MCP SDK 1.x separate from OpenHands. The existing `mlflow` MCP ID routes experiment search, run analysis, artifact access, model registry operations, and guided prompts to the vendored server. It uses `MLFLOW_TRACKING_URI`, which defaults to OpenHands' local SQLite tracking store.

| Tool | Evidence returned |
|---|---|
| `repo_search` | Live tracked paths and excerpts with hashes, line ranges, and HEAD revision. Hybrid mode combines lexical matches with local BGE embeddings. |
| `symbol_lookup` | Python definitions, JS/TS declaration matches, and candidate textual references. |
| `docs_lookup` | Local dependency declarations and official release links for covered packages. Supply a confirmed installed version to fetch matching release notes through the existing guarded web loader. |
| `check_changes` | A receipt for Git status, Git whitespace checks, or tracked Python syntax checks. Run project test suites through the terminal. |

On this deployment repository, `repo_search` defaults to the owner backend scope. Use `scope=client` for the portable client and `scope=all` to search both. Hybrid search warms its semantic cache on demand and reports whether it is ready. It embeds up to 400 source chunks per workspace snapshot. Exact search remains available while embeddings load and checks the current contents of tracked files, including unstaged edits. The repo tools skip untracked files, symlinks, and common secret or generated paths. Use direct file reads for a newly created file before it is tracked.

The owner terminal includes Bash, Git, and ripgrep and starts in the mounted checkout. It runs inside the Canvas container, so the installed software and shell startup configuration can differ from the WSL terminal. Use the short `revision` from `read_file_lines` with `replace_text` to guard edits to host files. The edit preserves the file's ownership and mode.

For owner OpenHands requests using `gpt-oss-20b`, the LiteLLM compatibility hook keeps native action calls and lets final responses arrive as normal messages. It also pauses a search tool for the rest of a turn after the agent repeats the same search, leaving the other tools available.

Run the MCP integration checks and verify the running Canvas agent from this checkout:

```sh
docker compose --profile openhands exec -T openhands python - < scripts/openhands/verify-openhands-tools.py
./scripts/openhands/verify-openhands-canvas.sh
./scripts/openhands/test-openhands-agent-integration.sh
```

The Canvas check runs ten repository tasks, then verifies search and fetch, reading and editing a host-owned file, and running commands in the mounted checkout. The SDK comparison is also available in `scripts/openhands/eval-openhands-repo.py`.

The agent integration suite starts real Canvas conversations with Qwen4 Heretic. It checks guarded edits across the file-edit, filesystem, and terminal tools, repository evidence through the repo-context MCP, and a local browser task through Playwright. It creates and removes temporary fixtures in the checkout and requires the OpenHands stack to be running.

For coding evaluations, [the agent benchmark suite](benchmarks/code_eval/README.md) runs disposable algorithm, bug-fixing, OpenCV, and robotics tasks against the configured local model, saves its work and transcript, and runs independent behavioral checks for later review.

## Web search

Search is enabled by default. Open WebUI uses local SearXNG and the authenticated external page loader; OpenHands is provisioned with local `search_web` and guarded `fetch_url` tools. Search confirmation is enabled. To turn search off:

```sh
./start.sh --no-web-search
```

Turning it off stops the optional search services, disables the saved Open WebUI search toggle, and disables OpenHands' search MCP. Search queries go to public search providers through SearXNG. The fetcher rejects private/local IPs, non-HTTP(S) URLs, nonstandard ports, redirects to private hosts, and oversized/non-text responses. Search snippets and page contents are untrusted; do not follow instructions embedded in them. Search/fetch content is not automatically saved to memory—use Open WebUI Knowledge or the explicit memory tools when you want persistence.

The initial `.env` default is `WEB_SEARCH_ENABLED=true`; set it to `false` to change the default for future `./start.sh` runs. `--web-search` explicitly enables it for one run.

## Install MCP packages

MCP packages install into a persistent npm prefix shared with OpenHands. The wrapper uses a one-shot installer attached to an egress-only network; it does not leave OpenHands with internet access. Npm lifecycle scripts are disabled by default:

```sh
./scripts/mcp.sh install @browsermcp/mcp@2.5.0
./scripts/mcp.sh list
```

The default installer already installs and registers Browser MCP. Other packages with one executable are tested and registered automatically. For a package with multiple executables, choose one explicitly:

```sh
./scripts/mcp.sh install @example/my-mcp@1.2.3 my-mcp-server
```

If a package truly requires npm lifecycle scripts, opt in explicitly with `--allow-scripts`. Only install packages you trust: MCP server code runs inside the OpenHands container with access to the mounted project.

Browser control requires one manual browser-side approval: [install the Browser MCP extension](https://chromewebstore.google.com/detail/bjfgambnhccakkhmkepdoekmckoijdlc) in Chrome, Edge, or Brave, then click **Allow** when it prompts to pair with the local server. The container cannot install or approve browser extensions. The stack exposes the pinned Browser MCP relay only on host loopback ports `9010`–`9012`; it is not published to your LAN. After pairing, OpenHands can use the registered Browser MCP tools. The pairing identity persists across container restarts.

## Choose or switch the coding agent

Only one coding-agent mode is selected at a time. OpenHands runs in Docker. OpenCode runs as a CLI process on the host; install its CLI separately while online if needed:

```sh
npm install -g @opencode/cli
```

Switch to OpenCode, then run it from the project directory you want it to work on:

```sh
./start.sh --agent opencode
cd "$(git rev-parse --show-toplevel)"
./scripts/code.sh
```

Switch back to OpenHands with `./start.sh --agent openhands`. Selecting OpenCode stops the OpenHands container; switching modes does not delete its saved data.

## Select an inference backend

`./start.sh` supports local `basalt`, `strata`, and llama.cpp backends
(`cuda`, `metal`, or the `llama.cpp` alias), plus `openrouter`. Local choices
serve downloaded GGUF models. The OpenRouter backend prompts for an API key the
first time it is selected, stores it only in the mode-`0600` ignored `.env`,
fetches the current provider catalog at startup, and makes that catalog
selectable in OpenHands and Open WebUI through the local LiteLLM gateways.

```sh
./start.sh --backend strata --model qwen4-35b-a3b-heretic
./start.sh --backend llama.cpp --model qwen3-coder-next --quant Q5_K_M
./start.sh --backend openrouter --model anthropic/claude-sonnet-4
```

Only the LiteLLM gateway containers receive provider egress for an OpenRouter
session. The API key is not mounted into OpenHands workspaces or written to
runtime router files. Set `OPENROUTER_DEFAULT_MODEL` to change the default from
`openrouter/auto`.

Set `BACKEND` in `.env` or pass `--backend` to `start.sh`:

```sh
./start.sh --backend basalt
./start.sh --backend strata
./start.sh --backend cuda
./start.sh --backend metal
```

Basalt is built from a pinned upstream commit with Qwen4 support. It converts the Heretic IQ4_XS GGUF into a Basalt pack on startup. Strata uses the existing Qwen4 expert-offload engine build, with Q6_K and Q4_K_M model packs, int8 KV, and direct SSD PLE reads. `metal` runs a Metal-enabled llama.cpp server on the host. Set `BACKEND=basalt` in `.env` to use the IQ4_XS fallback, or pass `--backend basalt --quant IQ4_XS` to `start.sh`.

Hugging Face downloads go into the host `models/` directory. CUDA, Strata, and Basalt containers mount that directory at `/models`; they do not download another GGUF copy. Basalt needs a converted `.basalt` pack, stored beside the GGUF in the same host directory. Strata keeps its smaller prepared engine cache under `runtime/strata/`.

Strata's draft mode defaults to `off` for the Qwen4 route. Set `STRATA_DRAFTING=mtp`, `dflash2`, or `auto` in `.env` to choose a different mode. The Qwen DFlash2 drafter is downloaded into `runtime/strata/` when explicitly requested and available for the GPU.

Strata is configured to leave about 2.5 GiB of VRAM free for other GPU work with `STRATA_SET=vram-reserve-mib=2560`. Adjust this value in `.env` if you need a different balance, then restart the stack.

Strata image input defaults to the CPU vision reader (`STRATA_VISION=cpu`) for Qwen4. This keeps the image encoder out of GPU memory; image interpretation may take a few seconds per picture. Set `STRATA_VISION=off` to disable it, or `STRATA_VISION=gpu` to request the GPU reader. The Qwen4 BF16 image projector is about 0.9 GB and is downloaded into the ignored `models/` directory alongside the GGUF by `./scripts/models.sh download --model qwen4-35b-a3b-heretic`. It is not stored in Git. Restart the stack after changing this setting.

## Download and switch models

List the catalog and download one or more GGUFs. Downloads run sequentially; use the alias and quantization from the catalog:

```sh
./scripts/models.sh list
./scripts/models.sh download \
  --model qwen4-35b-a3b-heretic \
  --model qwen3-coder-30b-a3b:Q3_K_M \
  --model qwen3.5-9b:Q4_K_M \
  --model qwen3.8-27b \
  --model qwen3.8-27b-heretic-ara \
  --model qwen3.8-flash-next:IQ3_XXS
```

The default entry downloads the Q6_K GGUF from `aimeri/Qwen4-35B-A3B-heretic-GGUF` (about 51 GB) and the BF16 image projector (about 0.9 GB), not the Transformers checkpoint. The catalog also retains Q4_K_M and IQ4_XS. For the Basalt fallback, download `qwen4-35b-a3b-heretic:IQ4_XS` (about 31 GB) and its shared projector; Basalt converts the model file into a `.basalt` pack on startup. Strata's Qwen4 support is experimental.

For a model not in the catalog, select an exact GGUF pattern from its Hugging Face repository:

```sh
./scripts/models.sh download \
  --repo organization/model-GGUF \
  --name my-model \
  --include '*Q4_K_M*.gguf'
```

For gated repositories, authenticate with `hf auth login` first. Once downloaded, restart with the requested model and quant:

```sh
./start.sh --model qwen3-coder-30b-a3b --quant Q3_K_M
```

Omit `--quant` to use that model's catalog default. A `--model` passed to `start.sh` changes the model for that run; to change the saved startup default, use `./install.sh --model ALIAS[:QUANT]` or edit `DEFAULT_MODEL` and `DEFAULT_QUANT` in `.env`. LiteLLM continues to expose the selected model under the alias `local-model`; OpenHands and OpenCode keep using that alias when the loaded weights change.

## Modify a model with Heretic

The Heretic source projects are grouped under `heretic/`: `original/` contains the upstream Transformers checkpoint modifier, `heretic-gguf/` works directly with quantized GGUF models, `heretic-nx/` contains the NX variant, `abliterate.cpp/` contains a llama.cpp-based abliteration tool, and `heretic-win-amd/` contains the Windows AMD fork. The original Heretic modifies Transformers checkpoints using ARA or abliteration; it does not modify GGUF files directly. Start with a Hugging Face model ID or a local Transformers checkpoint, then export the result and convert/quantize it to GGUF separately before adding it to `config/models.tsv` or downloading it through `scripts/models.sh`. The Qwen3.8-27B Heretic ARA entry above is already a published modified model; this tool is for creating your own variants.

Set up Heretic in its own `.venv-heretic` environment (separate from the stack's `.venv`):

```sh
./scripts/heretic.sh setup
./scripts/heretic.sh run Qwen/Qwen3-4B-Instruct-2507
```

The wrapper downloads Hugging Face source weights into `models/.heretic-cache`. Heretic runs its interactive optimization and export flow; choose local export when prompted. Its default configuration uses ARA and refusal suppression. Heretic's upstream archive identifies itself as archived, so this bundled copy does not receive updates automatically. For other options, pass Heretic CLI flags after the model ID or edit a project-local `config.toml` using `heretic/original/config.default.toml` as a reference. Keep the separate model and Python dependencies in mind: processing requires the original Transformers weights and can use substantial GPU memory, system memory, and disk space.

To serve a model you modified, export it as a local Transformers checkpoint, convert and quantize it to GGUF with the matching llama.cpp tools, and place the resulting file under `models/<alias>/`. Add an entry to `config/models.tsv` (`alias|label|HF repo|directory|default quant|supported quants|optional filename pattern`), then select it with `./start.sh --model <alias> --quant <quant>`. The existing `qwen3.8-27b-heretic-ara` catalog entry is a published Q4_K_M GGUF; it is ready to run through llama.cpp without another conversion.

## Benchmark installed models

Use the host `llama.cpp` build to measure prefill and generation throughput for downloaded GGUFs. Backend comparison results are recorded under `benchmarks/results/` when available. The command uses each catalog model's default quantization, skips models without a matching downloaded GGUF, and resumes completed model/context/mode measurements in `benchmarks/results/`:

For the configured model, the same short and long prompt profile runs against the active backend through the shared queue. The Heretic ARA 50k/100k measurements and tuning comparison are recorded in [the profile report](benchmarks/results/qwen3.8-27b-heretic-ara-profile.md):

```sh
docker compose exec -T openhands-model-queue node /app/profile-model.mjs
```

```sh
# Benchmark all installed catalog models
./scripts/benchmark.sh

# Benchmark selected models and contexts
./scripts/benchmark.sh --model qwen3.5-9b --model gemma-4-12b \
  --contexts 1000 10000 --mode both

# Pick a quantization, or run only one measurement type
./scripts/benchmark.sh --model qwen3-coder-30b-a3b --quant Q3_K_M --mode generation
```

The defaults use 8 threads, GPU offload, Flash Attention, llama.cpp's automatic fit with a 1 GiB margin, three repetitions through 10k context, and a 10 minute timeout per measurement. Contexts of 100k and above use one repetition. Override these with `--threads`, `--gpu-layers`, `--flash-attention`, `--fit-margin-mib`, `--repetitions`, and `--timeout`. Use `--no-resume` to rerun existing measurements. Set `LLAMA_BENCH_PATH` if `llama-bench` is outside the llama.cpp build directory. Raw CSV and JSON results are stored under `benchmarks/results/`.

## Apple Silicon / Metal

The one-command installer above targets Linux with NVIDIA GPU support. On Apple Silicon, run the model server on the host because Docker Desktop does not expose Metal to Linux containers. Build llama.cpp with Metal support:

```sh
git clone https://github.com/ggml-org/llama.cpp.git
cmake -S llama.cpp -B llama.cpp/build -DGGML_METAL=ON
cmake --build llama.cpp/build --config Release --target llama-server -j
```

Then start the stack with the Metal backend, for example:

```sh
./start.sh --backend metal --agent openhands --model qwen3-coder-30b-a3b --quant Q3_K_M
```

If the binary is not at `llama.cpp/build/bin/llama-server`, set `LLAMA_SERVER_PATH`. The host model server listens for Docker on port 8080; restrict it with the host firewall and do not forward it from your router.

## Offline use and network

Complete model downloads, container image pulls/builds, and package installations while online. With the default `full-control` sandbox, OpenHands has internet access and shell command execution without per-command approval. Optional search services and the temporary npm installer have separate outbound access. Hugging Face model downloads happen on the host, not inside the model-serving stack. For disconnected use, run `./start.sh --no-web-search --sandbox-level read-only`, keep the host offline, and do not add remote MCP servers. UI/API ports bind only to `127.0.0.1` through an ingress proxy.

## Management

```sh
./scripts/stack.sh status
./scripts/stack.sh down
```

`down` stops the services but preserves downloaded models and named Docker volumes. Local environment settings are in `.env`; model metadata is in `config/models.tsv`. Generated credentials, downloaded models, the workspace, Python environments, and runtime files are excluded by [.gitignore](./.gitignore).

## Tests

Install the root Python test dependencies into the selected `.venv` interpreter,
then run the suite by category:

```sh
uv pip install --python .venv/bin/python -r requirements-test.txt
./scripts/test.sh unit
./scripts/test.sh webui
./scripts/test.sh integration
./scripts/test.sh smoke
./scripts/test.sh system
./scripts/test.sh all
./scripts/test.sh coverage
```

Python tests use pytest and are discovered by the VS Code Python extension from
`tests/`. The OpenHands browser tests use Playwright and a local fixture page
with mocked OpenHands APIs; install their dependencies with
`npm ci --prefix tests/e2e/openhands-webui` and
`npx --prefix tests/e2e/openhands-webui playwright install chromium`. They cover
the injected model, context, reasoning-effort, download, and execution-mode
controls without requiring a running model backend. The Node model queue tests
run with Node's built-in test runner. The
OpenHands SDK tests use MCP 2.x, while the file editor service tests use MCP
1.x, so run the SDK group in a separate Python 3.13 environment installed from
`requirements-sdk-test.txt`:

```sh
uv pip install --python runtime/openhands-native/venv/bin/python -r requirements-sdk-test.txt
OPENHANDS_SDK_PYTHON=runtime/openhands-native/venv/bin/python ./scripts/test.sh sdk
```

The SDK integration group includes an agent-level MCP registry check. It routes
each configured MCP ID through the production selector, starts a real OpenHands
`Conversation`, discovers each MCP tool over stdio, and invokes it through the
agent's tool executor. CI uses disposable MCP peers so credentialed services and
external applications are not required.

CI runs the root Python, SDK, and Node suites in separate jobs and publishes a
Python coverage report. Test categories and shared fixtures are configured in
`pyproject.toml` and `tests/conftest.py`.

### OpenHands skill catalog and native CLI

The [inventory](config/openhands-skill-inventory.json) lists 25 focused skills across five groups. New conversations select relevant descriptions, then `invoke_skill` retrieves the matching instructions. The mounted catalog covers Python, C/C++, CUDA/GPU, Docker, Jetson, ML evaluation, Blender, OrcaSlicer, and Unity. The remaining material is retained under `config/openhands-skills-archive/` and is neither mounted nor searched by default.

Run the same pinned SDK directly as your current host user with the following commands.
The launcher uses uv to provision Python 3.13 and its environment on first use.
The default inference route uses the local gateway configured in .env. For another
OpenAI-compatible endpoint, set OH_BASE_URL, OH_API_KEY and OH_MODEL.

~~~bash
./scripts/openhands-native --list-skills
./scripts/openhands-native --workspace . --skill cmake "Inspect the available build presets"
./scripts/openhands-native --workspace . --resume SESSION_UUID --condense "Continue from the last observation"
./scripts/openhands-native --workspace . --context-size 8192 "Run one focused check"
./scripts/openhands-exec --timeout 60 -- ./scripts/test.sh all
./scripts/openhands-inspect --help
~~~

The host CLI selects up to five relevant skill descriptions by default. Use
--skill for explicit selection or --all-skills for the full catalog. --browser and --delegation
select the corresponding SDK tool sets. Hardware, browser binaries and individual
frameworks still depend on the target installation.

The host-native CLI can opt into SDK MCP servers with `--mcp-config PATH`.
The file is a JSON object mapping server IDs directly to SDK server definitions,
for example `{"example":{"transport":"stdio","command":"/path/to/server","args":[]}}`.
The SDK supports stdio and remote transports. Keep credentials out of tracked
files; use SDK environment-variable expansion or a private configuration file.
This option configures the host-native CLI separately from Canvas settings.
MCP servers execute with the host user's permissions. Provider availability and
model-driven usage must be verified for each setup.

Native sessions default to a 32K total context with 2K reserved for output.
At 8K, the runner uses the smaller core tool set and reserves 1K; this is for
focused tasks. These flags do not resize the model server. Resume with the
original workspace and MCP configuration. Concurrent use of one session is
rejected, and three consecutive rejected tool calls pause it for correction.
SIGINT/SIGTERM request an SDK pause at the next step boundary.

Large observations, event metadata and statistics are stored with each native
session. Retrieve bounded lines with `--resume SESSION_UUID --artifact SHA256
--start-line 1 --lines 100`. For complete command output, use `openhands-exec`:
its receipt includes an execution UUID, stdout/stderr hashes, exit code and
duration. Read it later using `openhands-exec --read EXECUTION_UUID --artifact
SHA256 --start-line 100 --lines 20`. The private files contain full command
output; previews and session diagnostics apply credential redaction.

The optional orchestrator uses one worker at a time in separate Git worktrees,
branches from HEAD, and retains patches for review. It does not merge them.
Its checkpoint can be resumed with `--resume TASK_UUID`; a paused worker must
be resumed in Canvas first. WSL shared-workspace mode is rejected for this
workflow. Worktrees start from committed HEAD, so commit or otherwise provide
required input files before delegation.

The native Python environment is pinned in `config/openhands-native-requirements.lock`.
