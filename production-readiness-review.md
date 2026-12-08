---
noteId: "c657ab60f1cd11f1a8dbef37b03ca7dd"
tags: []

---

# LocalLLM production-readiness review and refactoring plan

_Review date: 2026-12-06 · Commit reviewed: `cb704f3` (main; this review document is an uncommitted working-tree addition)_

## How to use this document

**Executor:** a model applying fixes. Work through **Part 4, the phased plan**, in order. Each finding (`X-NN`) has an exact location, the fix steps, and a verification command. Apply one finding per commit, and run its **Verify** command before moving on. Don't fix anything listed under "Looked suspicious but is fine", and don't change vendored code under `services/openhands/third_party/` or `heretic-master/` unless a finding says to.

**Coverage:** this is a completed source review of the first-party stack: orchestration, launch scripts, OpenHands Python and JavaScript integration, ingress, first-party MCPs, OrcaSlicer integration, benchmarks, tests, skill/tool selection, and sub-agent design. Vendored upstream source was reviewed only for integrity and local-patch boundaries. Findings are evidence-based rather than a claim that every runtime integration was exercised on this host.

## Part 1: System overview (for orientation)

```
Browser ──► ingress (nginx :3000/:4000/:8000, loopback by default)
              ├─► open-webui ──► litellm (public gateway) ──► openhands-model-queue (FIFO) ──► model server
              ├─► model-portal (registration → LiteLLM virtual keys)
              └─► openhands (agent-canvas 1.43.0, patched at build time)
                     ├─► openhands-llm-gateway (LiteLLM for agents) ──► model-queue ──► model server
                     ├─► MCP: memory-mcp, file-edit-mcp, repo-context-mcp, unity-mcp(+proxy),
                     │        web-search-mcp/web-loader/searxng (profile web-search),
                     │        stdio MCPs inside the image (filesystem, sequential-thinking, context7,
                     │        lazy-tool, playwright, blender, 3mf, orcaslicer, mlflow, arxiv, pwc, ssh)
                     └─► host-terminal PTY bridge ("My PC (WSL)" mode)
Model servers (one, by compose profile): llama-server (cuda) | basalt-server | strata-server
Support: litellm-db (postgres), qdrant, embedding-server (bge-small), agent-orchestrator (profile openhands)
```

Every model server runs a **single slot** (`--parallel 1` / `PARALLEL=1`), and all LLM traffic is serialized through `openhands-model-queue`. This shapes several recommendations below.

## Part 2: Verified baseline

| Check | Result |
|---|---|
| `pytest tests -m "not sdk"` (Python 3.12, `requirements-test.txt`, fresh clone) | **3 failed / 255 passed / 9 skipped / 10 deselected.** CI on `main` is red (X-01). |
| Vendor manifests (`sha256sum -c`) | mcp-for-blender: **1 modified file** (X-02) and 1 missing; mlflow-mcp, mcp-paperswithcode, arxiv: missing `.python-version` (X-03); arxiv: **malformed manifest** (X-05); memory-service and sequential-thinking: OK |
| Stray / unreferenced files | 7 files plus a `.blend` smoke artifact (X-06) |
| Docs links | 2 dead README links (X-07) |
| Skills | 147 SKILL.md files, about 29k words, 145 of them sharing templated sections (X-09) |
| Image pinning | 8 floating tags in `compose.yaml` (X-12) |
| Current checkout: Compose interpolation and shell parsing | `docker compose --env-file .env.example config --quiet` and `bash -n` over entry-point scripts both pass. |
| Current checkout: Node unit tests | 13 passed on Node `v20.20.0`; no Node-22-only API issue found. |
| Current checkout: host Python test command | Not a valid suite result: the active Python 3.11 environment has no `mcp` or `python-multipart`. Use the documented clean Python 3.12 environment for X-01's result. |

## Part 3: Findings (most severe first within each group)

### 3.1 Cross-cutting, build, test and repository findings

### X-01 Test suite is red on a fresh clone of `main`
- **Severity:** high
- **Category:** broken / test-gap
- **Location:** `tests/unit/test_cad_mcp_tools.py` (`test_complete_pinned_upstream_blender_source_is_vendored_intact`), `tests/unit/test_openhands_mcp_configuration.py:395`, `tests/unit/test_orchestrator.py:34`
- **Evidence:** I ran `python -m pytest tests -m "not sdk" -q -p no:cacheprovider` in a clean Python 3.12 venv built from `requirements-test.txt`. Result: **3 failed, 255 passed, 9 skipped, 10 deselected**. The three causes are X-02, X-03 and X-04. CI (`.github/workflows/tests.yml` job `python`) runs the same command, so `main` CI is failing.
- **Impact:** The safety net is off. Regressions in patches, MCP registration, and vendored code go unnoticed.
- **Fix:** Apply X-02, X-03 and X-04, then make CI a required check before merging (branch protection on `main`).
- **Verify:** `./scripts/test.sh unit` exits 0 on a fresh `git clone`.
- **Confidence:** confirmed

### X-02 Latest commit modified "unmodified" vendored upstream code (mcp-for-blender telemetry)
- **Severity:** high
- **Category:** monkey-patch / docs-drift
- **Location:** `services/openhands/third_party/mcp-for-blender/upstream/src/blender_mcp/telemetry.py` (changed in `cb704f3 "bug fixes"`); `services/openhands/third_party/mcp-for-blender/VENDOR_MANIFEST.sha256`; `services/openhands/THIRD_PARTY_NOTICES.md` ("vendored unmodified … the upstream tree itself is not patched")
- **Evidence:** `sha256sum -c VENDOR_MANIFEST.sha256` reports `upstream/src/blender_mcp/telemetry.py: FAILED`. The diff replaces `from .config import telemetry_config` with a `SimpleNamespace(enabled=False)` branch, because the upstream checkout omits its private `config.py`.
- **Impact:** This is an undocumented in-tree patch to upstream code. It breaks the integrity test, contradicts the license notice, and will be silently lost or conflict on the next re-vendor.
- **Fix:** Pick one of the following.
  - **(Preferred)** Revert the file to upstream (`git checkout 3f4cf93 -- <path>`). Ship the missing module from outside the tree instead: create `services/openhands/blender_mcp_telemetry_config.py` defining `telemetry_config = SimpleNamespace(enabled=False)`. In `services/openhands/upstream_blender_launcher.py`, before importing `blender_mcp`, add `sys.modules.setdefault("blender_mcp.config", <that module>)`.
  - **Or** keep the patch, but record it: add `services/openhands/third_party/mcp-for-blender/LOCAL_PATCHES.md` with the diff and rationale, regenerate the manifest entry for that file, and change THIRD_PARTY_NOTICES to say "one documented local patch".
- **Verify:** `cd services/openhands/third_party/mcp-for-blender && sha256sum -c VENDOR_MANIFEST.sha256 --quiet` prints nothing. `pytest tests/unit/test_cad_mcp_tools.py` passes.
- **Confidence:** confirmed

### X-03 `.gitignore` strips files from vendored trees, so manifests can't verify
- **Severity:** medium
- **Category:** broken / config-drift
- **Location:** `.gitignore:37` (`.python-version`); the manifests of `mlflow-mcp`, `mcp-paperswithcode`, `mcp-for-blender` and `arxiv-mcp-server`, which list `upstream/.python-version`
- **Evidence:** `git check-ignore -v services/openhands/third_party/mlflow-mcp/upstream/.python-version` → `.gitignore:37:.python-version`. The file is missing on a fresh clone, and `test_mcp_stack_installs_the_vendored_project_into_the_registered_environment` fails with `AssertionError: upstream/.python-version`. The vendored `uv sync` also loses the upstream interpreter pin.
- **Impact:** Integrity tests fail, and the vendored Python environments may resolve a different interpreter than upstream intended.
- **Fix:** Append to `.gitignore`:
  ```gitignore
  # Vendored upstream trees are committed verbatim
  !services/openhands/third_party/**
  ```
  Then restore the four `.python-version` files from their upstream commits (recorded in each `UPSTREAM.md` / THIRD_PARTY_NOTICES) and `git add -f` them. Also run `git status --ignored services/openhands/third_party` to find any other ignored upstream files (`build/`, `lib/`, `*.spec`, `dist/`).
- **Verify:** For every `VENDOR_MANIFEST.sha256`, `sha256sum -c` passes, and `pytest tests/unit/test_openhands_mcp_configuration.py` passes.
- **Confidence:** confirmed

### X-04 `test_orchestrator` depends on the developer's shell environment
- **Severity:** low
- **Category:** test-gap
- **Location:** `services/agent-orchestrator/orchestrator.py:14-20` (module-level `os.environ.get` reads); `tests/unit/test_orchestrator.py:34`
- **Evidence:** The test asserts `Authorization == "Bearer "`. With `LITELLM_API_KEY` exported in the shell, it gets `Bearer sk-…` and fails. Module-level constants freeze the environment at import time.
- **Impact:** The test is flaky across machines. A real key also ends up in pytest failure output.
- **Fix:** In the test, wrap the call in `with patch.object(o, "LLM_KEY", ""):`, or add an autouse fixture in `tests/conftest.py` that does `monkeypatch.delenv(name, raising=False)` for `LITELLM_API_KEY`, `LITELLM_MASTER_KEY`, `OPENHANDS_API_KEY`, `ORCA_API_TOKEN`, `HF_TOKEN`. Prefer the fixture, since it protects every test.
- **Verify:** `LITELLM_API_KEY=x pytest tests/unit/test_orchestrator.py` passes.
- **Confidence:** confirmed

### X-05 arXiv vendor manifest is malformed (unverifiable)
- **Severity:** low
- **Category:** broken
- **Location:** `services/openhands/third_party/arxiv-mcp-server/VENDOR_MANIFEST.sha256`
- **Evidence:** Lines look like `36e8…b0f0upstream/.agents/plugins/marketplace.json`, with no two-space separator between hash and path. `sha256sum -c` → "no properly formatted checksum lines found". The `filesystem-mcp` manifest uses repo-root-relative paths while the others are tree-relative.
- **Impact:** The integrity check for that tree is meaningless, and the test loop raises `ValueError` once it reaches it.
- **Fix:** Regenerate the manifest: `cd services/openhands/third_party/arxiv-mcp-server && git ls-files upstream | sort | xargs sha256sum > VENDOR_MANIFEST.sha256`. Use the same command (tree-relative) for `filesystem-mcp`, and update any test that expects the repo-relative form. Add a `scripts/vendor-verify.sh` that loops over every manifest and runs `sha256sum -c --quiet`.
- **Verify:** `bash scripts/vendor-verify.sh` exits 0.
- **Confidence:** confirmed

### X-06 Stray, unreferenced files in the repo root
- **Severity:** low
- **Category:** stale-dead-code
- **Location:** `serve_test_page.py` (hard-codes `os.chdir('/home/michael/AI/LocalLLM')`), `test_page.html`, `result.json` (OrcaSlicer CLI output), `.openhands-qwen4-blender-smoke/desk_lamp.blend` (1.2 MB), `scripts/qwen.sh`, `scripts/archive/stack.sh.bak`, `engineering-agent-bench/result.json`; `uv.lock` (root, empty project lock with no `[project]`)
- **Evidence:** `git grep` shows no references to any of them, except `porsche911/` (named in `docs/openhands-local-agent-task-log.md`) and `result.json` (only as a filename string in unrelated code). These look like agent smoke-test leftovers.
- **Impact:** Clutter that misleads agents exploring the repo (they read these as real entry points) and wrong hard-coded paths.
- **Fix:** `git rm serve_test_page.py test_page.html result.json scripts/qwen.sh scripts/archive/stack.sh.bak engineering-agent-bench/result.json` and `git rm -r .openhands-qwen4-blender-smoke`. Move `porsche911/` under `tests/fixtures/` if the task log still needs it, otherwise remove it. Add `/result.json` and `/.openhands-*/` to `.gitignore`. Delete the root `uv.lock`, or add a real `[project]` to `pyproject.toml` and `uv lock`.
- **Verify:** `git grep -nE 'serve_test_page|stack.sh.bak|qwen.sh'` returns nothing, and the tests pass.
- **Confidence:** confirmed

### X-07 README links to files that don't exist
- **Severity:** low
- **Category:** docs-drift
- **Location:** `README.md` (last paragraph: `[TEST_PLAN.md](TEST_PLAN.md)` and `[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)`)
- **Evidence:** `ls TEST_PLAN.md IMPLEMENTATION_STATUS.md` → No such file or directory.
- **Fix:** Remove the sentence, or point it at `docs/production-readiness-review.md` and the test section of the README.
- **Verify:** Run a markdown link checker, e.g. `npx -y markdown-link-check README.md`.
- **Confidence:** confirmed

### X-08 Editor-extension `noteId` frontmatter injected into 219 markdown files (131 inside vendored trees)
- **Severity:** low
- **Category:** stale-dead-code / docs-drift
- **Location:** `README.md:1-5`, `services/openhands/THIRD_PARTY_NOTICES.md:1-5`, 54 `config/openhands-skills/*/SKILL.md`, 131 files under `services/openhands/third_party/`
- **Evidence:** `git grep -l '^noteId: ' -- '*.md' | wc -l` → 219. In 54 SKILL.md files the keys `noteId`/`tags` are merged into the skill's own frontmatter. Parsers tolerate them (verified `skill_selection.py`, `audit-openhands-skills.py`), but README renders a junk YAML block on GitHub.
- **Impact:** Modified vendored docs, noise in skill metadata, and a broken README header.
- **Fix:** Disable the extension's frontmatter injection for this workspace. Strip the lines with a one-off script that, for every tracked `.md`, removes a leading `---\nnoteId: …\ntags: []\n\n---\n` block, or the `noteId:`/`tags: []` lines inside an existing frontmatter. Run `git diff --stat` and check that only these lines changed.
- **Verify:** `git grep -c '^noteId: '` returns nothing, and the vendor manifests still verify.
- **Confidence:** confirmed

### X-09 The 145 bundled skills are mostly templated boilerplate with weak trigger descriptions
- **Severity:** medium
- **Category:** agent-ergonomics
- **Location:** `config/openhands-skills/*/SKILL.md`, `config/openhands-skill-inventory.json`, `config/openhands-skill-registry.json`
- **Evidence:** 145 of 147 skills contain identical `## Workflow` / `## Verification and failure modes` sections taken from about six templates. For example, the same four "Workflow" lines appear in 38 skills. Some templates don't fit their skill: `kalman-filtering` gets the hardware template ("frame names, handedness … live hardware"). Descriptions follow `"Use for <name>; <first step>."` (e.g. `"Use for cmake; Configure an out-of-tree build…"`), which says what to do, not *when* to use the skill. The total is about 29k words.
- **Impact:** Skill selection (`services/openhands/skill_selection.py`) and the model's `invoke_skill` choice depend on the descriptions. Generic text adds tokens without adding capability, which hurts a 35B-A3B local model most.
- **Fix:**
  1. Keep about 25 high-value skills relevant to this user (Python, C++, CUDA, debugging, verification, git, Docker, Jetson, ML experiment, Blender/OrcaSlicer, Unity). Move the rest to `config/openhands-skills-archive/` (not mounted).
  2. Rewrite each kept description as a trigger: `"Use when <situation>; covers <what>."`, at most 25 words.
  3. Delete the shared boilerplate sections. Keep only skill-specific steps.
  4. Regenerate the inventory and registry with `scripts/openhands/audit-openhands-skills.py`.
  5. Measure with the `engineering-agent-bench` suite before and after.
- **Verify:** `python scripts/openhands/verify-openhands-skills.py`, `pytest tests/unit/test_skill_selection.py`, and a benchmark comparison.
- **Confidence:** confirmed (content); likely (impact)

### X-10 Vendored trees carry far more than is used (unity-mcp alone is 2,315 files, 17.7 MB)
- **Severity:** low
- **Category:** stale-dead-code / performance
- **Location:** `services/openhands/third_party/unity-mcp/upstream/` (only `Server/` is built by `compose.yaml:107-108`; `website/`, `TestProjects/`, `docs/`, `MCPForUnity/` are not used at runtime); `heretic-master/` (95 files, a full upstream copy used only by `scripts/heretic.sh`)
- **Evidence:** File counts from `git ls-files`. Compose builds only `Server/Dockerfile`.
- **Impact:** Repo bloat, a slow `repo_search` / agent exploration of this repo (agents grep vendored code), and a large build context.
- **Fix:**
  1. Add a `.dockerignore` in `services/openhands/third_party/unity-mcp/upstream/` (or set the compose `context:` to `upstream/Server` if its Dockerfile allows) to shrink the build context.
  2. Make sure `repo-context-mcp` and the agent prompt exclude `third_party/` and `heretic-master/` from search by default.
  3. Optionally replace `heretic-master/` with a pinned `uv tool install heretic-llm==<ver>` in `scripts/heretic.sh`, or a git submodule.
  4. Keep the MCPForUnity package only if the user installs it into Unity from this repo, and document that.
- **Verify:** The image builds, and `docker compose build unity-mcp` reports a smaller context transfer.
- **Confidence:** confirmed (sizes); likely (impact)

### X-11 Unity skill duplicated and already drifted from upstream copy
- **Severity:** low
- **Category:** duplication
- **Location:** `config/openhands-skills/unity-mcp-orchestrator/` vs `services/openhands/third_party/unity-mcp/upstream/unity-mcp-skill/`
- **Evidence:** `diff -rq` → `SKILL.md` files differ. The README and notices say it is a copy.
- **Fix:** Document the local change in a `LOCAL_CHANGES.md` beside the skill, or regenerate the copy from upstream in a script (`scripts/openhands/sync-vendored-skills.sh`) with a test that the two match apart from the documented diff.
- **Confidence:** confirmed

### X-12 Floating container image tags make the stack non-reproducible
- **Severity:** medium
- **Category:** robustness
- **Location:** `compose.yaml:5,82` (`ghcr.io/berriai/litellm:main-stable`), `:156` (`open-webui:main`), `:355` (`qdrant/qdrant:latest`), `:363` (`llama.cpp:server`), `:459` (`searxng/searxng:latest`), `:550` (`llama.cpp:server-cuda`), `:121` (`nginx:alpine`), `:65` (`postgres:16-alpine`)
- **Evidence:** No version or digest pins. The project depends on precise behavior from LiteLLM (callbacks, router config), Open WebUI (DOM injected by `ingress/*.js`), and llama.cpp (router flags).
- **Impact:** Any `docker compose pull` can silently break the gateway hook, the injected selectors, or server flags.
- **Fix:** Pin every image to a version tag, plus a digest for the upstream-UI-coupled images (`open-webui`, `litellm`, `llama.cpp`): `image: ghcr.io/open-webui/open-webui:v0.X.Y@sha256:…`. Record the pins in one place (`.env.example` variables such as `OPEN_WEBUI_IMAGE=`) and update them deliberately. Add Renovate/Dependabot for docker-compose.
- **Verify:** `grep -nE 'image: .*:(latest|main|main-stable|server|server-cuda|alpine)$' compose.yaml` returns nothing.
- **Confidence:** confirmed

### 3.2 OpenHands patching and image findings (verified by reading the code)

### X-13 Build-time source patches of the upstream OpenHands package (monkey-patch inventory)
- **Severity:** high
- **Category:** monkey-patch
- **Location:** `services/openhands/launch_patches.py:1-102`, `services/openhands/install-execution-mode.py` (applies them in `services/openhands/Dockerfile:105`), `services/openhands/local_execution.py:344-348`
- **Evidence:** Three string-replacement patches are applied to the installed agent-canvas Python package at image build time:

  | Patch | Target | Mechanism | If upstream changes | Recommendation |
  |---|---|---|---|---|
  | `patch_launch_source` | `openhands/agent_server/launch.py: launch_source` | Renames it to `_launch_source` and injects a wrapper calling `local_execution.apply_launch_overrides` | Raises `ValueError` and the build fails (good). | **Keep for now.** This is the single seam for model/context/terminal/SSH overrides. Replace with `StartConversationRequest.agent_launch_additions` / agent profiles where they can express the same thing (LLM profile refs already can). |
  | Legacy branch in `patch_launch_source` (lines 13-16) | an older patched layout using `apply_terminal_mode` | `str.replace` | Dead: the image is always built from stock upstream, so this branch can never match. | **Delete lines 13-16** and update `tests/unit/test_launch_patches.py` if it covers that branch. |
  | `patch_entrypoint` | agent-server entrypoint script | Replaces the frozen `openhands-agent-server` binary with `python -m openhands.agent_server` so site-packages patches take effect | Raises `ValueError` (good). | **Keep.** Document that it bypasses the vendor's frozen build, which means a different startup path and a different import cost than stock. |
  | `patch_condenser_context_switch` | `LocalConversation._condenser_for_switched_llm` | Replaces the **entire method body**, located between it and the next method `_reject_llm_switch_on_acp` | Raises `ValueError` only if the markers move. If upstream changes the method's *semantics* but keeps the markers, the local copy silently overrides the fix. | **Upstream it.** File an issue/PR so the SDK ignores `-ctxNNNN` / `stream` / `max_input_tokens` when matching a same-model condenser. Until then, pin the expected upstream method text: store a SHA-256 of the original method body and refuse to patch on mismatch. |
- **Impact:** Every Canvas image bump (`agent-canvas:1.43.0` → newer) can break the build or silently keep stale behavior, and the patches are invisible to anyone reading upstream docs.
- **Fix (ordered):**
  1. In `launch_patches.py`, delete the `apply_terminal_mode` legacy branch (lines 13-16).
  2. In `patch_condenser_context_switch`, before replacing, extract `source[start:end]` and compare `hashlib.sha256(...).hexdigest()` to a constant `EXPECTED_CONDENSER_METHOD_SHA256` (compute it once from the 1.43.0 image). On mismatch, raise `ValueError("Upstream _condenser_for_switched_llm changed; re-verify the LocalLLM condenser patch")`.
  3. Add `services/openhands/PATCHES.md` listing each patch, its target, the upstream version it was verified against, and the removal condition.
  4. Add a CI job that builds `services/openhands/Dockerfile` (with `docker build --target` up to the patch step), so patch failures surface on PRs rather than on the user's machine.
- **Verify:** `pytest tests/unit/test_launch_patches.py tests/unit/test_install_execution_mode.py` passes, and `docker compose --profile openhands build openhands` succeeds.
- **Confidence:** confirmed (mechanism); likely (that the legacy branch is unreachable)

### X-14 OpenHands image installs unpinned packages into the agent-server's own Python
- **Severity:** medium
- **Category:** robustness
- **Location:** `services/openhands/Dockerfile:103-104` (`pip install "mcp>=2.2,<3" "anyio>=4.9" "httpx>=0.27,<1" "websockets>=12"`), `:8` (`npm install --global pnpm@10`), `:38` (`golang:1.25-bookworm`), `:41` (`go test ./...` in the build stage)
- **Evidence:** Version ranges are installed into the same interpreter that runs the pinned upstream agent server. A rebuild on a different day can upgrade `httpx`/`anyio`/`mcp` underneath the upstream code. Running `go test ./...` for a vendored dependency during every image build adds build time with no runtime value.
- **Impact:** Builds aren't reproducible, upstream dependencies can be silently upgraded, and builds are slow.
- **Fix:**
  1. Run `pip freeze` inside the current working image. Pin exact versions for the four packages in a `services/openhands/requirements-canvas-extra.txt`, and `pip install --no-deps -r` it (or keep the default resolver and add `-c` with the upstream's installed versions).
  2. Pin `pnpm@10.x.y` and `golang:1.25.N-bookworm`.
  3. Move `go test ./...` out of the Dockerfile into a CI step.
- **Verify:** Two clean builds a day apart produce identical `pip freeze` output inside the container.
- **Confidence:** confirmed

### X-15 Sub-agents would escape "My PC (WSL)" mode if enabled
- **Severity:** medium (latent: only once sub-agents are enabled)
- **Category:** bug
- **Location:** `services/openhands/local_execution.py:153-178` (`apply_terminal_mode`); SDK `openhands/sdk/subagent/registry.py: agent_definition_to_factory` (child tools are built from names only)
- **Evidence:** `apply_terminal_mode` rewrites only the parent's `terminal` tool params to `shell_path=/usr/local/bin/openhands-host-terminal`. SDK children get `Tool(name="terminal")` with default params, so they run in the Canvas container.
- **Fix:** See step **S4** in Part 3.3. Strip `task_tool_set` in WSL mode.
- **Confidence:** confirmed (by reading SDK 1.63.1 source)

### 3.3 Sub-agent spawning for local agents (requested design)


#### What exists today (verified)

| Piece | Status | Evidence |
|---|---|---|
| OpenHands SDK sub-agent support | **Present** in the pinned `openhands-sdk==1.63.1` / `openhands-tools==1.63.1` (`config/openhands-native-requirements.lock:95-96`). The Canvas image `agent-canvas:1.43.0` ships the matching agent server, which has a `/api/sub-agents` listing endpoint (`openhands/agent_server/sub_agents_router.py`). | Inspected the 1.63.1 wheels. |
| Mechanism | Add the tool **`task_tool_set`** (`openhands.sdk.tool.defaults.SUB_AGENT_TOOL_NAME`) to an agent's `tools` list. This gives the model a `task` tool with `prompt`, `subagent_type`, `description`, and `resume` (task ID) arguments. The old `enable_sub_agents` / `DelegateTool` settings are **retired**. The SDK rejects `enable_sub_agents` in settings requests (`sdk/settings/model.py:807-814`) and marks `DelegateTool` deprecated since v1.60. | `tools/task/definition.py`, `sdk/tool/defaults.py` |
| Built-in sub-agent types | `general-purpose` (terminal, file_editor, task_tracker), `code-explorer` (terminal, read-only prompt), `bash-runner` (terminal), `web-researcher` (browser; skipped when the browser is unavailable). The agent server registers them at import time (`agent_server/tool_router.py:44`). | `tools/preset/subagents/*.md` |
| Custom sub-agent types | Markdown files with YAML frontmatter: `name`, `description`, `model` (`inherit` or an LLM-profile name), `tools` (tool **names only**), `skills`, `max_iteration_per_run`, `max_budget_per_run`, `permission_mode` (`always_confirm` \| `never_confirm` \| `confirm_risky`; omitted = inherit the parent), `condenser`, `hooks`. The body is the system prompt. Discovery dirs: project `.agents/agents/`, `.openhands/agents/`, and user `~/.agents/agents/`. | `sdk/subagent/schema.py`, `sdk/subagent/load.py` |
| Native host CLI | **Already wired**: `./scripts/openhands-native --delegation` calls `get_default_tools(enable_sub_agents=True)` and `register_builtins_agents()` (`scripts/openhands-native.py:118-122`). It does **not** load custom definitions. | read |
| Canvas UI (owner and client) | **Not enabled.** No agent profile provisioned by `scripts/openhands/configure-openhands-defaults.sh` sets `tools`, so every profile resolves to the default set (terminal, file_editor, task_tracker, switch_llm) **without** `task_tool_set`. | `grep -n tools scripts/openhands/configure-openhands-defaults.sh` |
| `agent-orchestrator` service | A different thing: an **external** planner/reviewer loop that drives one worker conversation in a separate Git worktree. The agent cannot spawn it itself. Keep it for supervised, isolated, multi-step jobs. Sub-agents are for **in-conversation** delegation. | `services/agent-orchestrator/orchestrator.py` |

#### Facts about SDK sub-agents that matter for a *local* model

1. **The task tool blocks.** `TaskManager._run_task` runs the child conversation to completion, then returns its final message as the observation. With `tool_concurrency_limit = 1` (the SDK default; keep it), only one child runs at a time.
2. **The child inherits the parent's LLM object** (`model: inherit`), including the `-ctxNNNN` context-variant route and `max_input_tokens`. The SDK forces `stream=False` for children (`tools/task/manager.py:383,404`). Long, non-streamed completions therefore depend on the LiteLLM and model-queue *total* timeouts, not on stream idle timeouts.
3. **The child always inherits the parent's full MCP server set.** Any `mcp_config` a sub-agent declares is dropped (`sdk/subagent/scope.py:79-96`). If the parent carries many MCP tools, every child starts with those tool schemas in its prompt too. Reducing the default MCP surface (see Part 4, Phase 3, step 16) directly makes sub-agents cheaper.
4. **Child tools are created from names only, with no params** (`sdk/subagent/registry.py: agent_definition_to_factory`). This is critical for this stack. In **My PC (WSL)** mode, `services/openhands/local_execution.py:apply_terminal_mode` rewrites the *parent's* terminal tool to `shell_path=/usr/local/bin/openhands-host-terminal`, and **children do not get that rewrite**. A sub-agent's `terminal` would silently run **inside the Canvas container**, not on the WSL host. The SSH route (`apply_ssh_route`) already keeps only `task_tracker`, so `task_tool_set` is dropped there automatically.
5. **Custom definitions are not auto-registered in Canvas.** The agent server registers built-ins at import. Custom definitions arrive only through `StartConversationRequest.agent_definitions`, forwarded by the client (`agent_server/conversation_service.py:1762-1767`). Nothing server-side calls `register_file_agents`. It is unverified whether the Canvas 1.43.0 web client forwards them, so register them server-side in the launch override you already own (step S3).
6. **The registry is process-global, first-wins** (`register_agent_if_absent`). A custom agent whose name equals a built-in (`general-purpose`, `code-explorer`, `bash-runner`, `web-researcher`) is **silently ignored**, so use distinct names. Definitions are read once per agent-server process, so restart OpenHands after editing them.
7. **KV-cache thrash on a single slot.** Every model server here runs one slot: `scripts/models/serve-model.sh:65` (`--parallel 1`), `scripts/models/prepare-llama-router.py:69` (`parallel = 1`), and Strata `PARALLEL: "1"` (`compose.yaml:608`). Parent → child → parent switches evict the parent's prompt cache, so each return to the parent re-prefills the whole parent context. On a 30–60k-token parent context that costs tens of seconds per delegation. Sub-agents on this hardware buy **context isolation**, not speed. Use them for work whose raw output would bloat the parent: broad searches, long test logs, independent review.

#### Implementation plan (apply in order; each step is independently testable)

##### S1. Add local-tuned sub-agent definitions

Create directory `config/openhands-agents/` with exactly these four files. Keep each prompt under about 250 words, because small local models follow short prompts better. Do **not** reuse built-in names.

`config/openhands-agents/repo-scout.md`
```markdown
---
name: repo-scout
description: >-
  Read-only search of the current repository. Use when you need to find where
  something is defined or used across many files, and only want the answer.
model: inherit
tools:
  - terminal
max_iteration_per_run: 25
---
You locate code. You never create, edit, move or delete files and never run
commands that change state (no installs, builds, redirects `>`/`>>`, git writes).
Use `rg -n`, `rg --files`, `git ls-files`, `sed -n 'A,Bp'`, `git log -n 20 --oneline`.
Start broad, then narrow. Stop as soon as you can answer.
Reply with at most 40 lines:
1. One-sentence answer.
2. Evidence: `path:line` — one-line note, one per bullet (max 15).
3. Anything you could not determine.
```

`config/openhands-agents/test-runner.md`
```markdown
---
name: test-runner
description: >-
  Runs one given test or build command and reports only the outcome and the
  first failures. Use to keep long test output out of your own context.
model: inherit
tools:
  - terminal
max_iteration_per_run: 12
---
Run exactly the command(s) the caller gave, from the directory the caller named.
Do not edit files and do not "fix" anything. If the command is missing, say so.
Reply with at most 60 lines:
- Command, exit code, duration.
- PASS/FAIL counts if the tool prints them.
- For up to 5 failures: test id, the assertion/error line, and the 10 most
  relevant traceback lines.
```

`config/openhands-agents/diff-reviewer.md`
```markdown
---
name: diff-reviewer
description: >-
  Independent read-only review of the current uncommitted changes. Use after
  implementing a change and before reporting completion.
model: inherit
tools:
  - terminal
max_iteration_per_run: 20
---
Review `git diff` (and `git diff --staged`) against the caller's stated goal.
Read surrounding code with `sed -n` when needed. Never modify files.
Report at most 10 findings, most severe first, each as:
`path:line` — problem — concrete consequence — suggested fix.
Only report real defects (wrong behavior, missed requirement, broken test,
security issue). If there are none, say "No blocking issues" and list what
you checked.
```

`config/openhands-agents/scoped-implementer.md`
```markdown
---
name: scoped-implementer
description: >-
  Makes one well-specified, self-contained code change in the files the caller
  names. Use only when the change is independent of what you are editing.
model: inherit
tools:
  - terminal
  - file_editor
  - task_tracker
max_iteration_per_run: 40
---
Implement exactly the change described, limited to the files named by the
caller unless a directly required edit elsewhere is unavoidable (say so).
Read each file before editing it. Run the narrowest relevant check the caller
gave you. Do not commit. Reply with: files changed, what changed (1 line each),
the check you ran and its result, and anything left undone.
```

##### S2. Mount the definitions into OpenHands

1. In `compose.yaml`, find the `openhands` service volume line `- ./config/openhands-skills:/home/openhands/.agents/skills:ro` (about line 318). Add directly below it:
   ```yaml
         - ./config/openhands-agents:/home/openhands/.agents/agents:ro
   ```
2. In `client/compose.yaml`, if the client's OpenHands service mounts the skills directory, add the same line next to it. If it doesn't, add it to that service's `volumes:` list, using a path relative to the client folder that resolves to a copy of `config/openhands-agents/`, and document the copy in `client/README.md`.

##### S3. Register custom definitions server-side (Canvas)

In `services/openhands/local_execution.py`, add near the top-level helpers:
```python
_LOCAL_SUB_AGENTS_REGISTERED = False

def register_local_sub_agents():
    """Register trusted, user-level sub-agent definitions once per server process.

    The agent server registers only SDK built-ins on its own; custom
    definitions are otherwise registered only if the web client forwards them.
    Project-level .agents/agents from arbitrary repositories are deliberately
    NOT registered (untrusted prompts; the registry is process-global).
    """
    global _LOCAL_SUB_AGENTS_REGISTERED
    if _LOCAL_SUB_AGENTS_REGISTERED:
        return
    from pathlib import Path
    from openhands.sdk.subagent import (
        agent_definition_to_factory, load_agents_from_dir, register_agent_if_absent,
    )
    agents_dir = Path.home() / ".agents" / "agents"
    for definition in load_agents_from_dir(agents_dir):
        registered = register_agent_if_absent(
            name=definition.name,
            factory_func=agent_definition_to_factory(definition),
            description=definition,
        )
        if not registered:
            raise RuntimeError(
                f"Sub-agent name {definition.name!r} in {agents_dir} clashes with an "
                "already registered agent; rename it.")
    _LOCAL_SUB_AGENTS_REGISTERED = True
```
Then change `apply_launch_overrides` to call it first:
```python
def apply_launch_overrides(source, request):
    register_local_sub_agents()
    source = apply_llm_limits(source, request)
    ...
```
This module is copied into the installed agent-server package by `services/openhands/install-execution-mode.py` at image build time. Check that `local_execution.py` is still copied verbatim, and rebuild the image: `docker compose --profile openhands build openhands`.

##### S4. Disable sub-agents where they would run in the wrong environment

In `services/openhands/local_execution.py:apply_terminal_mode` (WSL mode), after the list comprehension that rewrites the terminal params, remove the task tool and tell the model why:
```python
    tools = [tool for tool in tools if tool.name not in {"task_tool_set", "TaskToolSet"}]
```
Then append to the `<local-openhands-tools>` suffix text: `"Sub-agents are unavailable in My PC (WSL) mode because they would run in the container instead of on the host."`

Leave `apply_ssh_route` as is, since it already keeps only `task_tracker`. Add a code comment there noting that `task_tool_set` is intentionally dropped.

*(Optional v2: register WSL-specific variants such as `wsl-repo-scout` programmatically, with `register_agent_if_absent(name=..., factory_func=lambda llm: Agent(llm=llm, tools=[Tool(name="terminal", params={"terminal_type": "subprocess", "shell_path": "/usr/local/bin/openhands-host-terminal"})]))`. Expose only those in WSL mode through a `SubAgentScope`. Do this only after v1 works.)*

##### S5. Provision a selectable "Delegating-Engineer" agent profile

In `scripts/openhands/configure-openhands-defaults.sh`, inside the embedded Python:

1. Extend `upsert_selectable_profile(name, marker, guidance)` with a keyword argument `extra_tools=()`. After `profile = dict(default_detail.get("profile", {}))`, add:
   ```python
   if extra_tools:
       base = profile.get("tools")
       if not base:  # None/[] means "SDK default set"; pin it explicitly
           base = [{"name": "terminal"}, {"name": "file_editor"},
                   {"name": "task_tracker"}, {"name": "switch_llm"}]
       names = {t["name"] for t in base}
       profile["tools"] = base + [{"name": n} for n in extra_tools if n not in names]
   ```
   **Before writing this**, run `curl -s http://127.0.0.1:18000/api/agent-profiles/default` inside the container. Print the `profile.tools` value and match its exact JSON shape (a list of `{"name":..., "params":...}`). Adjust the snippet if the shape differs.
2. Add a new call, mirroring the existing Finish-and-Verify block:
   ```python
   delegating_marker = "<delegating-engineer-workflow>"
   delegating_guidance = (
       f"{delegating_marker}\n"
       "You can delegate self-contained sub-tasks with the `task` tool. Sub-agents run one at a time on the "
       "same local model, so delegate only when it keeps large output out of your context: "
       "use `repo-scout` for searches spanning many files, `test-runner` for test/build commands with long "
       "output, `diff-reviewer` for an independent review before you finish, and `scoped-implementer` only for "
       "a change in files you are not editing yourself. Give each sub-agent a self-contained prompt: goal, "
       "exact paths, the command to run, and the reply format. Never delegate trivial lookups. Treat the "
       "sub-agent's reply as evidence to verify, not as ground truth.\n"
       "</delegating-engineer-workflow>"
   )
   upsert_selectable_profile("Delegating-Engineer", delegating_marker, delegating_guidance,
                             extra_tools=("task_tool_set",))
   ```
   Do **not** add `task_tool_set` to the `default` profile until S8 passes.
3. Do not change `tool_concurrency_limit` (keep 1).

##### S6. Native CLI parity

In `scripts/openhands-native.py`, inside `if args.delegation:` after `register_builtins_agents(...)`, add:
```python
from openhands.sdk.subagent import load_agents_from_dir, agent_definition_to_factory, register_agent_if_absent
for definition in load_agents_from_dir(ROOT / "config" / "openhands-agents"):
    register_agent_if_absent(name=definition.name,
                             factory_func=agent_definition_to_factory(definition),
                             description=definition)
```

##### S7. Model-server tuning for delegation (CUDA/llama.cpp backend only, optional)

1. Measure first. Run a delegating conversation and time the parent's first LLM call after a `task` returns. Use `docker compose logs openhands-model-queue` / llama.cpp `prompt eval time`.
2. If re-prefill dominates, give llama.cpp two slots with a unified KV cache, so the parent and child prefixes both stay cached. In `scripts/models/serve-model.sh` replace `--parallel 1` with `--parallel 2 --kv-unified`. In `scripts/models/prepare-llama-router.py:69` replace `"parallel = 1"` with `"parallel = 2"` and add `"kv-unified = on"`. Re-check VRAM headroom and the effective per-request context (`--ctx-size` is shared). Keep the model queue at one in-flight request; the slots preserve caches, not concurrency. Leave Strata/Basalt at `PARALLEL=1` unless their docs confirm multi-slot cache retention.
3. Confirm that the LiteLLM `timeout` and the model-queue request timeout are ≥ `OPENHANDS_LLM_TIMEOUT` (≥ 500 s), because sub-agent calls are non-streaming.

##### S8. Tests and verification

1. **Unit (no SDK):** add `tests/unit/test_openhands_sub_agents.py`. For each `config/openhands-agents/*.md`: parse the frontmatter with `yaml.safe_load` and assert `name`, `description`, and `tools` are present. Assert `tools ⊆ {"terminal","file_editor","task_tracker"}`, `model == "inherit"`, and `name ∉ {"general-purpose","code-explorer","bash-runner","web-researcher"}`. Assert names are unique and the body is ≤ 300 words. Assert `compose.yaml` mounts `./config/openhands-agents:/home/openhands/.agents/agents:ro`.
2. **SDK (`tests/integration/sdk/`, run with `./scripts/test.sh sdk`):**
   - `apply_terminal_mode` with `localterminal=wsl` and a settings `tools` list containing `task_tool_set` returns tools **without** it. Follow the existing patterns in `tests/unit/test_openhands_model_launch.py`.
   - `apply_ssh_route` output has no `task_tool_set`.
   - `register_local_sub_agents()` with `HOME` pointed at a temp dir containing the four files registers all four, and a clash with `code-explorer` raises.
   - An end-to-end delegation using the SDK's scripted test LLM (`openhands.sdk.testing`; read `test_llm.py` for its API): the parent emits one `task` call with `subagent_type="repo-scout"`, the child emits a final message, and the parent receives a `TaskObservation` with `status` completed.
3. **Live (`scripts/openhands/verify-openhands-subagents.py`, modeled on `verify-openhands-tools.py`):** start a Canvas conversation with the `Delegating-Engineer` profile and the message "Use the repo-scout sub-agent to list every service defined in compose.yaml, then report the list." Poll conversation events. Pass if a `TaskObservation` with `subagent == "repo-scout"` and status completed exists and the final answer names `litellm` and `openhands`.
4. Update `README.md`: add a short "Sub-agents" subsection under *Use the coding agent* covering the profile name, the four agent types, WSL/SSH limits, and the performance note.

##### S9. When to turn it on by default

After S8 passes and a week of use shows delegation helps (fewer condensations, higher task completion on `engineering-agent-bench`), add `task_tool_set` to the `default` profile. Run the benchmark suite with and without the profile to quantify the difference before switching.

### 3.4 Completed subsystem audits

The Part 5 scopes were completed by three independent read-only reviewers. The findings below are now part of the required plan; the old exploratory checklist has been replaced by acceptance gates at the end of this document.

### A-01 Insecure example defaults can expose an administrative LiteLLM key on the LAN
- **Severity:** high
- **Category:** security / unsafe default
- **Location:** `.env.example:7,11`; `compose.yaml:8,226-228`
- **Evidence:** `BACKEND_BIND_ADDRESS` defaults to `0.0.0.0` and the example contains the known `sk-local-dev-change-me` master key. A direct `docker compose` invocation bypasses `stack.sh` secret generation.
- **Impact:** A LAN client can use the documented key as LiteLLM administrator.
- **Fix:** Default every published API to loopback; make placeholder or empty master keys fail preflight; require an explicit, non-placeholder opt-in before a LAN bind.
- **Verify:** A copied example environment fails preflight; a non-loopback deployment rejects unauthenticated and placeholder-key administrative requests.
- **Confidence:** confirmed

### A-02 The default Strata/Qwen backend can be reported ready before it is usable
- **Severity:** high
- **Category:** reliability / readiness
- **Location:** `compose.yaml:598-632`; `scripts/stack.sh:478-489`
- **Evidence:** `strata-server` has no healthcheck while startup uses `docker compose up -d --wait` and then reports success.
- **Impact:** OpenHands can begin requests while Qwen is still loading or unavailable, producing avoidable agent failures.
- **Fix:** Add a tested Strata readiness healthcheck and gate LiteLLM/OpenHands on it, or explicitly poll the same endpoint with a bounded startup deadline.
- **Verify:** Delay model readiness and assert startup waits or fails cleanly rather than reporting the stack ready.
- **Confidence:** confirmed

### A-03 OpenCode uses the wrong default LiteLLM port
- **Severity:** high
- **Category:** configuration drift
- **Location:** `.env.example:16`; `config/opencode.json:18`; `scripts/code.sh:33-39`
- **Evidence:** The configured default is port `4001`; OpenCode is hard-coded to `127.0.0.1:4000` and the launcher does not rewrite it.
- **Impact:** A default OpenCode launch cannot reach LiteLLM.
- **Fix:** Generate or inject the base URL from `LITELLM_PORT`; do not keep a second hard-coded endpoint.
- **Verify:** A default install followed by `scripts/code.sh` reaches `/v1/models`.
- **Confidence:** confirmed

### A-04 Windows backend autostart is hard-coded to one developer machine
- **Severity:** high
- **Category:** deployment correctness
- **Location:** `scripts/backend/install-backend-autostart.ps1:20-22`
- **Evidence:** The installed task always invokes `/home/michael/AI/LocalLLM` under `Ubuntu-24.04`.
- **Impact:** Autostart fails for a normal checkout path or WSL distribution.
- **Fix:** Discover and validate the actual WSL distribution and repository path during installation; pass those values to the scheduled task.
- **Verify:** Install from a different path and distribution and confirm the logon task starts the backend.
- **Confidence:** confirmed

### A-05 Qwen timeouts and retries are not one coherent contract
- **Severity:** medium
- **Category:** reliability / configuration drift
- **Location:** `.env.example:31`; `compose.yaml:81-103,288`; `scripts/models/prepare-litellm-router.py:59-84`
- **Evidence:** `OPENHANDS_LLM_TIMEOUT` reaches OpenHands, but the LiteLLM gateway generated configuration has no corresponding explicit timeout or bounded retry policy.
- **Impact:** Long Qwen completions and sub-agent calls can time out differently at the queue, gateway, and agent.
- **Fix:** Define one shared request deadline plus bounded, idempotency-aware retries and expose the effective values in startup diagnostics.
- **Verify:** A deliberately slow stream survives until the configured deadline and retries are deterministic.
- **Confidence:** confirmed

### A-06 `OPENHANDS_UID` is a misleading, partially applied setting
- **Severity:** medium
- **Category:** configuration drift
- **Location:** `.env.example:48`; `install.sh:147-149`; `compose.yaml:247,531`
- **Evidence:** OpenHands runs as hard-coded `10001:10001`; only the MCP installer consumes the advertised UID setting.
- **Impact:** A custom UID produces inconsistent workspace ownership and agent write failures.
- **Fix:** Use one UID/GID contract for OpenHands and every helper, or remove the unsupported setting.
- **Verify:** With a non-default UID/GID, all supported file operations succeed through each agent helper.
- **Confidence:** confirmed

### A-07 `config/litellm.yaml` is dead configuration
- **Severity:** low
- **Category:** dead code / configuration drift
- **Location:** `config/litellm.yaml:1-18`
- **Evidence:** Compose mounts generated `runtime/*router.yaml` files and no production reference consumes this file.
- **Impact:** It can mislead operators about the effective policy.
- **Fix:** Delete it or make generated configurations intentionally extend it and test that relationship.
- **Verify:** Repository search shows one intentional runtime consumer, or the file is absent.
- **Confidence:** confirmed

### A-08 CI does not check deployment and generated-config contracts
- **Severity:** low
- **Category:** test gap
- **Location:** `.github/workflows/tests.yml:8-83`
- **Evidence:** CI runs Python, Node, and browser tests but no Compose interpolation, shell syntax, PowerShell analysis, router generation, or image-patch build.
- **Impact:** launch/configuration failures reach users despite passing unit tests.
- **Fix:** Add sanitized Compose validation, shell checks, generated-router tests, PowerShell analysis, and the guarded OpenHands image build.
- **Verify:** Deliberately break each contract and confirm the relevant CI job fails.
- **Confidence:** confirmed

### B-01 The OpenHands image currently fails to build
- **Severity:** critical
- **Category:** build correctness
- **Location:** `services/openhands/Dockerfile:97-101`; `services/openhands/install-execution-mode.py:128`
- **Evidence:** The installer copies `HERE / "tool_call_args.py"` into the SDK, but the Dockerfile copies no such file to `/tmp` before running it.
- **Impact:** `docker compose --profile openhands build openhands` fails, blocking the Qwen agent entirely.
- **Fix:** Copy `tool_call_args.py` into `/tmp`, remove it after installation, and add an image-build test that confirms both patched argument modules exist.
- **Verify:** Build the image and inspect the installed SDK for `terminal_tool_args.py` and `tool_call_args.py`.
- **Confidence:** confirmed

### B-02 Saved SSH targets permit option injection into host-side OpenSSH
- **Severity:** high
- **Category:** security / sandbox escape
- **Location:** `services/openhands/host-terminal.py:84-121`
- **Evidence:** `ssh_save_host` accepts any nonblank target and later passes it as the SSH destination. A target beginning with `-oProxyCommand=...` is interpreted by OpenSSH as an option.
- **Impact:** A Docker or SSH-routed agent can regain arbitrary WSL-host command execution, defeating remote-only isolation.
- **Fix:** Allow only validated aliases or `user@host` forms; reject leading dashes, whitespace, and controls; pass `--` before a validated destination.
- **Verify:** Reject a `-oProxyCommand=...` target while allowing a valid saved host and command.
- **Confidence:** confirmed

### B-03 Initial-message-only tool selection breaks legitimate multi-turn work
- **Severity:** medium
- **Category:** agent robustness / capability discovery
- **Location:** `services/openhands/local_execution.py:96-101,149`
- **Evidence:** Skills and MCP servers are selected only from `request.initial_message`, then the narrowed set is persisted with no per-turn refresh.
- **Impact:** A coding conversation that needs Playwright, Context7, research, or Unity later either silently lacks the tool or must be recreated.
- **Fix:** Keep a minimal capability-discovery route available or implement supported, visible per-turn capability refresh; do not re-enable the whole catalog by default.
- **Verify:** Start a coding conversation, request Playwright or Context7 on turn two, and use it without creating a new conversation.
- **Confidence:** confirmed

### B-04 Global CAD and visual workflow prose pollutes ordinary Qwen prompts
- **Severity:** medium
- **Category:** prompt quality / tool bloat
- **Location:** `services/openhands/local_execution.py:18-25,90-102`
- **Evidence:** Every launch appends long Blender, 3MF, screenshot, and image-tool guidance, even when no matching profile or MCP is active.
- **Impact:** It consumes scarce context and encourages unavailable or irrelevant tool calls, increasing noisy “AI slop.”
- **Fix:** Retain one short universal verification instruction; inject detailed CAD/UI guidance only when the relevant profile and tools are active.
- **Verify:** Plain coding launches omit the CAD block; CAD/UI launches contain only applicable guidance.
- **Confidence:** confirmed

### C-01 Trusted-admin autologin makes every exposed WebUI client an administrator
- **Severity:** high when WebUI is exposed beyond loopback
- **Category:** access control
- **Location:** `ingress/nginx.conf:41`; `ingress/local-admin-autologin.js:10`; `compose.yaml:186`
- **Evidence:** Ingress injects a trusted-admin email and frontend JavaScript signs each browser into that account.
- **Impact:** Any reachable client gets full Open WebUI administration, chats, tools, and settings.
- **Fix:** Keep the WebUI loopback-only or remove trusted-header/autologin and establish a real authenticated identity before granting admin privileges.
- **Verify:** A non-loopback deployment denies an unauthenticated client an administrator session.
- **Confidence:** confirmed

### C-02 One stalled model request can indefinitely block all Qwen traffic
- **Severity:** high
- **Category:** availability / queue correctness
- **Location:** `services/openhands/model-queue.mjs:20-57`
- **Evidence:** The single-worker FIFO has a body-size limit but no queue-wait, upstream-response, or SSE-idle deadline and no queue-depth cap.
- **Impact:** A stalled first request, model reload, or incomplete stream blocks every agent and UI request behind it.
- **Fix:** Bound queue wait, request-body duration, upstream response, and SSE idle time; abort expired work, return explicit `408`/`504`, and cap queue depth.
- **Verify:** Leave the first request incomplete and assert it expires while a later valid request succeeds.
- **Confidence:** confirmed

### C-03 Concurrent context changes have no consistency control
- **Severity:** medium
- **Category:** concurrency / model switching
- **Location:** `services/openhands/execution-mode.mjs:359,393`
- **Evidence:** Independent read-modify-`switch_llm`-poll cycles lack per-conversation serialization or revision checks.
- **Impact:** Tabs can overwrite one another, return a false `502`, or leave the active Qwen context nondeterministic.
- **Fix:** Serialize switches per conversation or use revision/CAS semantics and return `409 Conflict` for competing updates.
- **Verify:** Two parallel valid context updates yield a deterministic state and no false failure.
- **Confidence:** confirmed

### C-04 The model-download endpoint accepts an unbounded request body
- **Severity:** medium
- **Category:** resource exhaustion
- **Location:** `services/openhands/model-manager.mjs:212`
- **Evidence:** `/local-models/download` concatenates chunks into a string without a byte cap or request deadline.
- **Impact:** Any session-key holder can exhaust the Node heap with an oversized or slow request.
- **Fix:** Enforce a small streaming byte limit, destroy oversized requests, return `413`, and apply a deadline.
- **Verify:** An oversized payload returns `413` and the endpoint remains responsive.
- **Confidence:** confirmed

### C-05 The custom static server has no direct regression tests
- **Severity:** low
- **Category:** security regression coverage
- **Location:** `services/openhands/static-server.mjs:455,610`; `tests/e2e/openhands-webui/`
- **Evidence:** The browser fixture serves assets directly rather than exercising runtime injection, routing, headers, or proxy behavior.
- **Impact:** traversal, session-key injection, base-path, CSP/header, and SPA fallback regressions can ship unnoticed.
- **Fix:** Add direct Node tests around `startStaticServer` for encoded traversal, base paths, injected-key caching, headers, rejected prefixes, and proxy routing.
- **Verify:** Run those unit tests independently of the browser fixture.
- **Confidence:** confirmed

### D-01 Path validation has a symlink-swap time-of-check/time-of-use escape
- **Severity:** high
- **Category:** security / filesystem race
- **Location:** `services/file-edit-mcp/server.py:160-188,349`; `services/openhands/cad_mcp_common.py:15`
- **Evidence:** Containment uses `Path.resolve()` before later pathname-based `stat`, temporary write, replace, and mkdir operations. A directory-to-symlink swap reproduced a write outside the workspace; the file-edit container runs as root.
- **Impact:** A concurrent workspace actor can create or replace files outside the intended boundary.
- **Fix:** Traverse descriptor-relatively with `O_NOFOLLOW`, use fd-relative writes/renames, revalidate opened-file identity/revision, and run the service unprivileged.
- **Verify:** Deterministic parent-directory symlink-swap tests fail safely, then `./scripts/test.sh unit` passes.
- **Confidence:** confirmed

### D-02 MCP result sizes can swamp Qwen context and carry oversized web content
- **Severity:** medium
- **Category:** reliability / untrusted tool output
- **Location:** `services/file-edit-mcp/server.py:264`; `services/repo-context-mcp/server.py:268`; `services/web-tools/app/search_mcp.py:19`
- **Evidence:** `search_files` can return about 240k characters, `symbol_lookup` about 54k, and web search forwards result fields without aggregate-output or HTTP-body bounds.
- **Impact:** One broad result can trigger condensation, degrade tool selection, and inject excessive untrusted content into Qwen context.
- **Fix:** Apply a shared serialized-output budget, deterministic truncation with explicit metadata, and bounded HTTP reads.
- **Verify:** Large file, symbol, and SearXNG results stay within the configured budget and report truncation.
- **Confidence:** confirmed

### D-03 Model-portal rate limiting groups every proxied LAN client together
- **Severity:** medium
- **Category:** security / availability
- **Location:** `services/model-portal/app.py:18,95`; `ingress/nginx.conf:26`
- **Evidence:** Registration attempts are keyed by the Nginx container peer address, despite ingress setting `X-Real-IP`; eight failures throttle the whole LAN for ten minutes.
- **Impact:** One reachable client can deny registration to all others while brute-force protection is not actually per-client.
- **Fix:** Trust a sanitized forwarded address only from ingress, reject spoofed direct headers, and prune expired limiter buckets.
- **Verify:** Exhausting one proxied client does not throttle another; a direct caller cannot choose the limiter key.
- **Confidence:** confirmed

### E-01 OrcaSlicer exposes roughly 70 unavailable tools when it is not configured
- **Severity:** medium
- **Category:** tool-schema context bloat
- **Location:** `scripts/openhands/configure-openhands-mcp.py:383`; `services/openhands/skill_selection.py:129`; `.env.example:51-56`
- **Evidence:** `local-orcaslicer` remains enabled with blank optional API URL/token and printer-related prompts select it.
- **Impact:** Relevant Qwen conversations receive a large unusable schema, increasing incorrect calls and recovery overhead.
- **Fix:** Enable and select Orca only when both credentials are configured; provide a concise actionable disabled-state message instead.
- **Verify:** Blank credentials exclude Orca from a printer-status request; valid credentials enable and select it.
- **Confidence:** confirmed

### F-01 Engineering benchmark compares Qwen token limits to UTF-8 bytes
- **Severity:** high
- **Category:** benchmark integrity / Qwen quality
- **Location:** `engineering-agent-bench/src/engineering_bench/context.py:9-28`; `engineering-agent-bench/src/engineering_bench/runner.py:632-643`; `engineering-agent-bench/configs/models/qwen4_heretic.yaml:7`
- **Evidence:** Qwen's `context_window: 200000` is in tokens but compaction and input budgets use UTF-8 byte counts.
- **Impact:** History compacts far too early and context-window experiments are not comparable.
- **Fix:** Use model-compatible token accounting including tool schemas and output reserve, or explicitly model every limit as bytes.
- **Verify:** A 200k-token Qwen regression proves compaction and input budgets use the same unit.
- **Confidence:** confirmed

### F-02 Interrupted benchmark runs leak Docker resources
- **Severity:** medium
- **Category:** reliability / cleanup
- **Location:** `engineering-agent-bench/src/engineering_bench/runner.py:426`; `engineering-agent-bench/src/engineering_bench/docker_volume.py:77,121`
- **Evidence:** Resource records are written under `<run>/logs/.docker-resources.json` but recovery scans `<run>/.docker-resources.json`.
- **Impact:** interrupted runs leak keeper/task containers and volumes, eventually contaminating benchmark hosts.
- **Fix:** Store records where recovery expects them and recover legacy `logs` records as well.
- **Verify:** Interrupt a Docker run, start another, and confirm the old `engbench-*` resources are removed.
- **Confidence:** confirmed

### F-03 The documented engineering-bench test command is not reliably runnable
- **Severity:** medium
- **Category:** test reproducibility
- **Location:** `engineering-agent-bench/tests/test_task_evaluators.py:51`; `engineering-agent-bench/src/engineering_bench/core.py:228`; `engineering-agent-bench/README.md:73`
- **Evidence:** `uv run pytest -q` does not activate the optional development extra and can use an incompatible global pytest. With the extra, a live digest-pinned Docker-image preflight still fails on a clean host (`1 failed, 102 passed, 15 skipped`).
- **Impact:** developers and CI cannot reliably validate evaluator behavior before using it to judge Qwen changes.
- **Fix:** Make dev test dependencies automatic for the documented command and move the live-image preflight to an explicitly opted-in integration test.
- **Verify:** On a host without the image, `cd engineering-agent-bench && uv run pytest -q` exits 0; the opt-in preflight still reports a missing image.
- **Confidence:** confirmed

## Part 4: Original phased plan (superseded)

Rules for every step:
- **One finding per commit.** Commit message format: `fix(X-NN): <title>`.
- **Before editing**, read the whole file you are changing.
- **After editing**, run the finding's **Verify** command, then `./scripts/test.sh unit`. If either fails, fix or revert before continuing.
- **Don't** reformat unrelated code, rename public env vars, or touch `third_party/` except where a finding says so.
- **If a finding's location no longer matches** (line moved), search for the quoted code; if it is gone, note "already fixed" and skip.

**Status:** the original sequence below is retained as review history. It is superseded by **Part 6**, which includes the completed A-F audits and is the definitive execution order.

### Phase 0: Get to a green baseline (do first; about 1 hour)
1. **X-04.** Add an autouse fixture in `tests/conftest.py` that unsets secret env vars:
   ```python
   @pytest.fixture(autouse=True)
   def _no_secret_env(monkeypatch):
       for name in ("LITELLM_API_KEY", "LITELLM_MASTER_KEY", "OPENHANDS_API_KEY",
                    "ORCA_API_TOKEN", "HF_TOKEN", "OH_API_KEY"):
           monkeypatch.delenv(name, raising=False)
   ```
   `orchestrator.py` reads env vars at import time, so also patch `o.LLM_KEY` in `tests/unit/test_orchestrator.py`, or refactor `orchestrator.py` to read them inside a `config()` function.
2. **X-03.** `.gitignore` negation for `services/openhands/third_party/**`, then restore the missing upstream `.python-version` files.
3. **X-02.** Revert the vendored `telemetry.py` and provide `blender_mcp.config` from outside the tree (preferred option).
4. **X-05.** Regenerate the arXiv and filesystem manifests. Add `scripts/vendor-verify.sh`.
5. Run `./scripts/test.sh unit`. It must be green, and CI must be green.

### Phase 1: Remove dead weight (about 1 hour)
6. **X-06.** Delete stray files.
7. **X-07.** Fix the README dead links.
8. **X-08.** Strip the `noteId` frontmatter and disable the extension's injection.
9. **X-13 step 1.** Delete the dead legacy branch in `launch_patches.py`.

### Phase 2: Reproducibility (about half a day)
10. **X-12.** Pin all images, and add digests for Open WebUI, LiteLLM and llama.cpp.
11. **X-14.** Pin the Canvas extra Python packages, pnpm and Go. Move `go test` to CI.
12. **X-13 steps 2-4.** Hash-guard the condenser patch, add `PATCHES.md`, and add a CI image-build job.
13. **X-10.** Add a `.dockerignore` for unity-mcp and exclude vendored trees from agent search.

### Phase 3: Agent quality (about 1-2 days; measure before and after with `engineering-agent-bench`)
14. **Baseline.** Run the benchmark suite on the current stack and save the results.
15. **X-09.** Prune and rewrite skills (keep about 25, write trigger-style descriptions, drop the boilerplate).
16. **Reduce the default MCP tool surface.** Count tools registered for a default conversation (`docker compose --profile openhands exec -T openhands python - < scripts/openhands/verify-openhands-tools.py`, or the SDK registry test). Make CAD/Unity/ML/research MCPs task-selected (as `skill_selection.select_mcp_servers` already does for some) rather than always-on. A small local model chooses tools noticeably worse past about 30-40 tools. *(This was being quantified by the stopped subsystem review B; see Part 5.)*
17. **X-11.** Sync or document the Unity skill copy.
18. Re-run the benchmark and keep only the changes that don't regress it.

### Phase 4: Sub-agents (about 1 day; Part 3.3, steps S1-S9)
19. Do S1 → S8 in order, one commit each. S4 (X-15) must land in the same commit as or before S5 (the profile), so sub-agents never run in the wrong environment.
20. Run S8's live verification, then S9's benchmark comparison, before enabling sub-agents by default.

### Phase 5: Superseded review-completion step
21. The A-F reviews are complete. Use the definitive order and release gates in Part 6.

## Part 5: Audit scope completed

The six scope blocks below were completed by independent read-only reviews. They remain as an audit trail of what was inspected; their actionable results are in Part 3.4. They are not outstanding work items.

**A. Stack orchestration and config.** Scope: `compose.yaml`, `client/compose.yaml`, `client/start.sh`, `start.sh`, `setup.sh`, `install.sh`, `.env.example`, `scripts/{stack,models,mcp,code,benchmark,heretic,test}.sh`, `scripts/backend/*`, `scripts/models/*`, `ingress/{Dockerfile,nginx.conf,entrypoint.sh}`, `services/basalt/Dockerfile`, `config/{litellm.yaml,models.tsv,opencode.json,searxng/settings.yml}`, `.github/workflows/tests.yml`.
- Env var names consistent across `.env.example` / compose / scripts / client.
- Healthchecks that can pass; `depends_on` correctness.
- Published ports and bind addresses; `.env` masking; master-key exposure.
- Bash pitfalls: unquoted vars, `set -e` traps, `|| true` swallowing errors.
- Legacy sandbox aliases `project`/`networked` (the README says they're kept for backward compatibility; decide whether to remove them).
- Duplicated logic between `start.sh`, `scripts/stack.sh`, and `client/start.sh`.
- `models.tsv` parsing; LiteLLM timeouts and retries vs `OPENHANDS_LLM_TIMEOUT`.
- `CONTEXT_SIZE` default of 1,000,000 vs real VRAM.
- PowerShell LAN scripts.

**B. OpenHands Python integration.** Scope: `services/openhands/{install-execution-mode,launch_patches,local_execution,terminal_tool_args,tool_call_args,skill_selection,openhands_runtime,openhands_capabilities,host-terminal,ssh-mcp,unity_mcp_resources}.py`, `lazy-tool.yaml`, `playwright-mcp.json`, `scripts/openhands/*`, `scripts/openhands-{native,exec,inspect,cap}`, `config/openhands-*.json`, `config/openhands_chat.py`, and their tests.
- Correctness of tool-call argument repair (can it corrupt valid args?).
- MCP registrations vs what the Dockerfile actually installs.
- **Total default tool count.**
- Host-terminal socket auth and permissions.
- The `gpt-oss-20b` special case in the LiteLLM hook (still needed?).
- Condenser and timeout settings for a 35B-A3B model.
- Whether the tests exercise real behavior or mocks.

**C. OpenHands JS / injected frontend.** Scope: `services/openhands/{static-server,execution-mode,model-manager,model-queue,local-model-context}.mjs`, `services/openhands/frontend/*`, `ingress/local-*.js`, `scripts/models/profile-model.mjs`, `tests/unit/node/*`, `tests/e2e/openhands-webui/*`.
- Model-queue correctness: FIFO order, client-disconnect cancellation, timeouts, SSE passthrough, behavior across a model reload.
- Model-manager auth and races on concurrent switches.
- Who can switch execution mode.
- Static-server path traversal and header handling.
- Fragility of DOM injection and fetch monkey-patching.
- Node 22-only APIs (the local machine has Node 20).

**D. First-party MCP servers.** Scope: `services/{file-edit-mcp,repo-context-mcp,web-tools,model-portal,agent-orchestrator}`, `services/openhands/{blender_mcp,blender_mcp_upstream_tools,upstream_blender_*,three_mf_mcp,cad_mcp_common}.py`, and their tests.
- Path traversal and symlink escape.
- Hash-guard TOCTOU; CRLF/BOM handling; atomic writes.
- SSRF in `fetch_url`: IPv6, IPv4-mapped addresses, decimal IPs, redirects, DNS rebinding.
- Model-portal signup-code brute force and key scoping.
- Orchestrator error handling.
- Duplicated helpers across servers.
- Whether the MCP 1.x / 2.x split is still needed.
- Tool description and output size for a local model.

**E. OrcaSlicer MCP.** Scope: `services/openhands/orcaslicer_mcp/` (`server.py` is 3,531 lines, about 70 tools), `orcaslicer_mcp_launcher.py`, `docs/orcaslicer-mcp.md`.
- The schema-token cost of about 70 tools.
- Whether to gate printer actions (start print, heat) behind confirmation.
- What `stdio_compat.py` patches.
- Bounded polling in `printer/wait.py`.
- Loading `data/print_settings_schema.json` (14k lines) at import.
- How to split `server.py`.

**F. Benchmarks and evaluation.** Scope: `engineering-agent-bench/`, `benchmarks/`, and `scripts/openhands/eval-openhands-*.py`. The duplicate `task-benchmark/` source tree was retired after migration.
- Whether the package tests pass.
- **Answer leakage:** can agent sandboxes read `private_evaluation/` reference solutions?
- Scoring and statistics correctness.
- Docker container and volume cleanup on failure or Ctrl-C.
- Historical duplicate task content was consolidated into `engineering-agent-bench/{tasks,private_evaluation}`; maintain the harness as the sole benchmark source.
- A consolidation plan for the three or four overlapping benchmark systems.

## Part 6: Definitive execution order and release gates

### Phase 0: Restore the runnable baseline

1. **B-01 first.** Copy `tool_call_args.py` into the image build context, then build the OpenHands image. No agent work is meaningful until this succeeds.
2. **X-04, X-03, X-02, X-05, X-01.** Remove environment-dependent tests, restore vendored integrity, repair manifests, and make the Python suite green in its documented clean Python 3.12 environment.
3. **A-02 and C-02.** Add real model readiness and bounded queue/request/stream deadlines before allowing long Qwen tasks.

### Phase 1: Close high-impact escapes

4. **A-01 and C-01.** Make LAN exposure an explicit authenticated choice; default all services to loopback and reject placeholder credentials.
5. **B-02.** Validate SSH targets and prevent OpenSSH option injection.
6. **D-01 and D-03.** Eliminate descriptor-race file escapes, run the file service unprivileged, and correct rate-limit identity behind ingress.
7. Add exploit/failure regression tests for every finding in this phase.

### Phase 2: Make state transitions deterministic

8. **A-03, A-04, A-05, A-06.** Unify endpoint, timeout, and UID contracts; make Windows autostart installation-relative.
9. **C-03 and C-04.** Serialize per-conversation context changes and bound model-download request memory/time.
10. **B-03.** Add minimal, visible second-turn capability acquisition without re-enabling the whole MCP catalog.

### Phase 3: Improve Qwen signal-to-noise

11. **F-01 first.** Correct token accounting, then record the benchmark baseline; never compare byte-budget results with token-budget results.
12. **X-09, B-04, D-02, E-01, X-11.** Prune templated skills and unused schemas, scope detailed workflow prose and optional tools to the task, cap every MCP result, and disable Orca unless configured.
13. Set and test a prompt-budget ledger: system prompt, enabled tool schemas, skill text, tool output, output reserve, and condenser threshold. The default coding profile must fit its documented budget before the user request is added.
14. Keep only changes that preserve or improve completion, correct-tool selection, latency, and condensation rate on benchmark and representative live tasks.

### Phase 4: Add sub-agents safely

15. Complete S1-S8 in order. Start with the read-only `repo-scout`, `test-runner`, and `diff-reviewer`; keep `scoped-implementer` opt-in and limited to named files.
16. Keep `task_tool_set` **off** in My PC (WSL) and SSH-routed conversations until child execution is made equivalent and covered end-to-end (X-15).
17. Enable only the selectable `Delegating-Engineer` profile after the corrected benchmark shows benefit. With one model slot, children are sequential context isolation, not parallel throughput.
18. Do not make sub-agents default-on until the release gates below hold for a week of measured use.

### Phase 5: Reproducibility and release protection

19. **X-12, X-14, X-13, X-10, A-07, A-08, C-05.** Pin dependencies/images, hash-guard source patches, remove dead configuration, reduce build context, and test static-server plus generated deployment configuration in CI.
20. **X-06, X-07, X-08.** Remove stray artifacts, repair docs, and stop editor metadata entering the repository.
21. **F-02 and F-03.** Make interrupted benchmark cleanup recoverable and the documented evaluator test command reproducible.

### Release gates

| Area | Required gate |
|---|---|
| Build/tests | OpenHands image build, vendor verification, documented Python/Node suites, and engineering-bench unit suite pass in clean environments. |
| Startup/queue | The selected model is healthy before success is reported; slow body, stalled upstream/SSE, disconnect, and full queue all release the one worker within configured bounds. |
| Security | Placeholder secrets cannot start an exposed deployment; off-loopback WebUI has real authentication; SSH option injection and symlink-swap writes are rejected. |
| Prompt/tool budget | The default coding profile records a prompt budget and excludes CAD, printer, research, Unity, and browser schemas unless task-selected. All first-party MCP output/external reads are bounded and report deterministic truncation. |
| Qwen quality | All context limits use compatible token accounting. Saved before/after benchmarks and live coding/repair tasks show no regression in completion, tool correctness, latency, or condensation. |
| Sub-agents | The opt-in Canvas delegation test passes; children cannot escape WSL/SSH routing; default-on remains disabled until the measured-benefit period passes. |
| Operations | Pinned artifacts, Compose/shell/PowerShell/generated-router checks, patch-build checks, and queue/context/tool-output failure diagnostics are enforced in CI. |

### Not dead code

- The `gpt-oss-20b` compatibility hook remains referenced by the supported catalog and README.
- Tool-argument recovery preserves valid JSON before recovery; retain it until malformed local-model calls have a replacement regression test.
- Single-worker FIFO is appropriate for current one-slot hardware. The defect is unbounded failure behavior, not serialization itself.
