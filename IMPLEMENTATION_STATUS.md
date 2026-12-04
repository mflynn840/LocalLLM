---
noteId: "8ca3e9e0ed3811f18cc4bf548aaf502a"
tags: []
---

# OpenHands tooling overhaul: implementation checklist

Last updated: 2026-12-01. Checked items refer to the evidence and scoped
implementation below. An artifact passing its grader is distinguished from an
agent finishing within its iteration budget. Earlier failures are retained.

## Phase 0: Audit and baseline

- [x] Inspect repository, working tree and existing records; preserve unrelated changes.
- [x] Identify Canvas 1.43.0, SDK/tools 1.63.1, native CLI and WSL bridge boundaries.
- [x] Audit MCP, skills, terminal, model routing and context configuration.
- [x] Re-run existing baseline tests before implementation: 35 Python and 3 Node tests passed.
- [x] Establish matched coding trials using the same local model, hardware, fixture, temperature, input/output limits and tool set, varying the selected skill. Both produced correct changes but exhausted their 20-iteration wrap-up budget; no capability or speed improvement is claimed.
- [x] Complete the capability matrix and native/external implementation choices.

## Phase 1: Core infrastructure

- [x] Export registered/available/usable/exposed tools and exact native schemas using the installed SDK.
- [x] Reuse SDK contracts and implement demonstrated gaps: private journals, durable execution receipts, bounded artifact retrieval, exclusive sessions, repair budget, serialized file-edit writes.
- [x] Verify terminal, editing, search and task state with actual agent calls and independent coding checks.
- [x] Verify stale revisions, competing writes, bulk validation and workspace escapes in the file-edit service's own MCP 1.x environment.

## Phase 2: Models and context

- [x] Verify structured tool calls on the active local backend; inject an unknown tool and missing arguments, then observe real-model recovery within a bounded run.
- [x] Verify SDK streaming against the actual backend.
- [x] Measure tokenizer/schema/skill overhead and progressive disclosure. Full skill metadata: 5,550 tokens; five selected descriptions: 317. Full native tool metadata does not fit an 8K total budget with a 2K output reserve.
- [x] Implement and run an 8K core-tool mode with a 1K output reserve; native launcher and same-session resume finish successfully.
- [x] Fix the small-context condenser threshold so fixed prompt overhead does not cause repeated condensation before useful work.
- [ ] Complete the real compaction/resumption and long-output acceptance run and record its final independent checks.

## Phase 3: MCP infrastructure

- [x] Isolate optional startup failures; preserve disabled definitions; fail on invalid manifests and API errors.
- [x] Validate host-native MCP definitions without logging supplied credentials.
- [x] Exercise real stdio discovery, invocation and resource retrieval; actual model calls the healthy arithmetic provider while another is offline.
- [x] Read live Canvas settings and inspect Context7, Serena, Playwright, local memory/repo/file-edit/search registrations.
- [x] Verify dynamic discovery, runtime server addition, timeout recovery, post-start crash isolation and child cleanup in both native and Canvas SDK environments.
- [x] Fix millisecond timeout configuration, Serena language selection/UV permissions, and Playwright cache/profile permissions.
- [x] Centralize registration and add reproducible provider/runtime audit commands.
- [ ] Apply built containers and verify persisted worktrees/provider state after recreation, once in-container acceptance work finishes.

## Phase 4: Essential integrations

- [x] Retrieve a Python 3.13.9 API reference through Context7, preserve its upstream source URL and implement/test against the correct Python interpreter.
- [x] Use Serena through the actual agent to find a project function definition and a real caller.
- [x] Exercise Playwright navigation, DOM evaluation and local button interaction through an actual agent; observed output is 42. Initial wrap-up hit its iteration limit; bounded continuation is recorded separately.
- [x] Verify local search; GitHub has no configured credentials and is explicitly excluded from authenticated acceptance.
- [ ] Finish the final search/retrieval/provider probe after deployment.
- [x] Record observed versions, provenance, licenses and execution/data boundaries. Pin all 180 observed native Python distributions. Do not claim a fully locked or vulnerability-audited stack.

## Phase 5: Specialized engineering

- [x] Run a real-agent synthetic vision, held-out linear-regression, IQ-power, identity-rotation and equivalence/performance pipeline; independently rerun and inspect its artifacts.
- [x] Verify exact image pixels (64 foreground pixels), deterministic non-timing metrics, dataset hash, slope 3, intercept 2 and held-out MSE 0.
- [x] Verify actual skill invocation and shared quaternion/benchmark helpers through the agent. Initial engineering run skipped invocation; focused follow-up passed and the original failure is retained.

## Phase 6: Orchestration

- [x] Correct active-profile lookup against the real Canvas API.
- [x] Use independent worktrees from HEAD, one active worker and bounded worker/review budgets; reject shared-workspace WSL delegation.
- [x] Persist worker IDs atomically before polling; reuse them on resume; pause timed-out workers; lock concurrent supervisor runs.
- [x] Verify interrupted checkpoint recovery and hard review limits with targeted tests.
- [x] Run two actual delegated assignments and independently verify separate worktrees, disjoint writes, correct contents, sequential execution and unchanged original repository.
- [x] Add persistent worktree storage and copy existing worktrees before container recreation; preserve Serena state in the existing persistent state volume.

## Phase 7: Verification and handoff

- [x] Run targeted checks during changes and broader checks at boundaries; retain failures and corrected runs.
- [ ] Finish final A–L evidence aggregation, deployment smoke and handoff review.
- [x] Compare matched baseline trials and report measured outcomes without claiming an improvement.
- [x] Rebuild Canvas, file-edit and orchestrator images and validate Compose/Python/JavaScript syntax.
- [ ] Refresh architecture, capability matrix, MCP status, test plan, known issues and model handoff with final results.
- [ ] Request Sol review after the final implementation/handoff.

## Acceptance evidence tracking

- [x] A: actual Serena definition and reference lookup in the unfamiliar project.
- [x] B: multi-file implementation, added tests, documentation and independent behavior checks; matched trials hit the finish budget, recorded explicitly.
- [ ] C: final independent grading of the five-defect debugging run.
- [x] D: Context7 versioned reference and tested implementation, with source attribution.
- [ ] E: finish the browser scenario's bounded continuation; interaction/artifact checks already pass.
- [x] F: exact synthetic vision geometry and inspected image artifacts.
- [x] G: reproducible training/evaluation with held-out IDs and dataset hash.
- [x] H: equivalence assertions and measured original/optimized timings.
- [x] I: agent uses a healthy MCP tool and terminal while an optional provider is unavailable.
- [ ] J: finish long-context selective retrieval and actual compaction checks.
- [ ] K: finish interrupted-task resume with preserved decisions/results/full output.
- [x] L: bounded actual delegation, distinct worktrees, disjoint writes and unchanged original repository.

## Verification scope and explicit limits

The active backend is Qwen3-Coder-30B-A3B-Instruct Q3_K_M, exposed as
`local-model`, on an RTX 5080 (16,303 MiB), with the llama.cpp server configured
for 100,000 tokens and one inference slot. This pass does not certify every
catalog model, every context size, physical RF/robotics hardware, hosted-service
availability, browser-extension pairing, or authenticated GitHub operations.
Raw fixture transcripts, state and artifacts remain under `runtime/phase7/`
and `runtime/code-eval/`; share only reviewed summaries.
