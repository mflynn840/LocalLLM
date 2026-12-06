---
noteId: "9db3a840f1a911f1945c0fdb2f7dd66f"
tags: []

---

noteId: "b00931d0f1a011f1945c0fdb2f7dd66f"
tags: []

---

# OpenHands local agent reliability task log

This log tracks the requested OpenHands, Qwen4, context, visual iteration, and CAD-tool changes. Deployment is deliberately deferred until source checks and the image build are ready; the user authorized the subsequent OpenHands restart.

## Requested behavior and status

- [x] Accept the extra `description` field agents may supply for terminal calls.
- [x] Normalize an empty native Qwen terminal argument payload as the documented empty-command poll while rejecting other malformed arguments.
- [x] Keep Docker file tools pointed at the complete mounted workspace. The file-edit MCP container was recreated and its `/projects/porsche911/render.png` path was verified visible (2,075,190 bytes).
- [x] Provide a workspace-bounded PNG/JPEG `view_image` MCP response containing real image pixels, and verify the built-in OpenHands `file_editor(command="view")` returns an `ImageContent` for a generated render. The default profile names `local-file-edit_view_image` and explains that it returns pixels for visual review.
- [x] Enable Qwen4 Heretic's vision capability in OpenHands and confirm an actual user image reaches vision input. Continue using image content, not a textual statement that the model cannot see.
- [x] Update the visual iteration instructions to direct the agent to render CAD work and capture UI screenshots when useful, then inspect those images with `file_editor` or the image-returning MCP and iterate. Refresh stale saved visual-instruction markers rather than silently leaving old guidance in place.
- [x] Preserve the reasoning-effort selector, model selector/downloader, and context selector as distinct controls in the composer. Effort levels are capability driven.
- [x] Offer context sizes through 250,000 in measured steps and use the model/server ceiling when restricting options.
- [x] Apply a context change to an existing local-model conversation using OpenHands `switch_llm`, set its model variant and `max_input_tokens`, then read the conversation back and confirm both fields before reporting success.
- [x] Make the context control show the active conversation's effective setting. Explain that usage statistics describe the previous model reply until another reply records usage under the new context window.
- [x] Add focused Blender and 3MF-maker MCPs for CAD conversations; direct tool calls return render image content, provide full `bpy` scripting and scene inspection, package multipart STL/OBJ as millimeter 3MF with materials/transforms, inspect/validate packages, and safely repair unambiguous resource-ID collisions.
- [x] Expose the 3MF maker's part manifest as structured MCP arguments instead of requiring the agent to construct a JSON string.
- [x] Add `scripts/openhands/setup-blender.sh`, pin the official Blender 4.2.5 archive by SHA-256, run it automatically for OpenHands startup, and ignore the 1.3 GB installed application directory so it stays out of Git.
- [x] Register `local-blender` and `local-3mf-maker` in the OpenHands MCP configuration and select them only for relevant CAD tasks.
- [x] Rebuild OpenHands with the final changes, register the built-image MCP commands, then recreate only the OpenHands service once all pre-restart checks are green.
- [x] After restart, verify OpenHands UI and selector asset health, all three composer controls, model downloader behavior, context selection, default visual instructions, CAD MCP tool list and render/image-content return. Recheck the terminal repair and Blender workspace permissions after the latest image build.

## Findings

- The original malformed terminal error came from an empty Qwen tool-argument string being decoded as JSON before it reached the empty-command poll behavior.
- Qwen4 Heretic reports vision support in the running OpenHands SDK. The built-in `file_editor` image path returns actual `ImageContent`; the earlier lack of render inspection was instruction/tool discovery, not absent Qwen vision.
- OpenHands' context-use meter is based on the most recently recorded model usage. Changing a conversation's LLM immediately changes its configured `max_input_tokens`; the displayed usage denominator refreshes on the next model reply. The custom selector now distinguishes the applied context from this historical usage sample and verifies the active conversation state after applying a change.
- The OpenHands image was rebuilt and only that service was recreated. The live Canvas responds with HTTP 200, its model-selector asset responds with HTTP 200, and the previously verified composer controls remain in the served frontend.
- No Blender or 3MF-maker MCP existed in the prior OpenHands settings. The workspace Blender build is 4.2.5; its registered operators do not include a native 3MF exporter, so the agent should export parts as STL/OBJ and use the dedicated 3MF package tool.
- OpenHands MCP protocol discovery succeeded against the running service for both source implementations: Blender exposes `blender_info`, `inspect_blend`, `run_blender_script`, `render_blend`; the 3MF maker exposes `create_3mf_from_meshes`, `inspect_3mf`, `repair_3mf_resource_ids`, `validate_3mf`.
- The CAD unit suite covers the structured 3MF manifest, Blender save/render, and workspace boundary checks. The live OpenHands API lists the Blender, 3MF, Sequential Thinking, file-edit and filesystem tools.
- Blender direct smoke test created a `.blend`, inspected a cube mesh, rendered a PNG, and returned a real `image/png` result. The 3MF maker's output passed the independent engineering-bench CAD evaluator.
- Existing `porsche911/porsche_911.3mf` (416,485 bytes) has 118 duplicated object/material resource IDs. The new tool repaired a temporary copy to unique resource IDs while preserving other ZIP entries; the original project file was not modified.
- Blender binary files remain local under `tools/blender-4.2.5-linux-x64/`; `.gitignore` now excludes this exact directory. The setup script's idempotent existing-install check passed without downloading another archive.

## Pre-restart verification

- [x] Python unit suite for CAD tools, CAD task selection, and OpenHands MCP registration: 34 passed before the structured manifest change.
- [x] OpenHands MCP discovery: all 8 Blender/3MF tools listed successfully by the running OpenHands API.
- [x] Node model-selector tests pass after restart. The live composer had previously been exercised for Qwen4, effort selection, and context selection; selector assets still return successfully after this restart.
- [x] Shell syntax and Blender setup script idempotence: passed for the installed Blender 4.2.5 build.
- [x] Focused terminal parser/installer tests: 8 passed; CAD MCP tests: 5 passed, including a real Blender save/render smoke test.
- [x] Shell and Python syntax checks, `git diff --check`, OpenHands image build, and targeted OpenHands restart.
- [x] Reapplied profile/default and MCP configuration after restart; the 3D Design Studio profile update and Sequential Thinking tool registration completed without errors.

## Recent user reports (2026-12-06)

- [x] A file read returned clean numbered lines, while successful `replace_file_lines` / `replace_text` calls rendered their unified diffs as one JSON string full of escaped `\\n` sequences. Successful edit tools now return a readable multiline summary and diff; bulk edit responses also use readable output with a combined-size cap. Focused file-edit tests pass.
- [x] The agent claimed local file MCP tools could not see host files and proposed using `sed`. The mount boundary was underspecified in the dynamic My PC (WSL) instructions. They now state that the WSL terminal sees host paths, while `local-file-edit` is a separate Docker service scoped to the project mounted at `/projects`; the agent must verify the exact path/error and choose the filesystem that contains it.
- [x] The agent blamed heredoc transfer for a malformed generated script. A 250-line heredoc was transferred and executed intact in a host-terminal bridge smoke check; the transcript's visible `[?2004h` / `[?2004l` strings were bracketed-paste terminal controls. The bridge strips those controls, and the prompt now asks the agent to inspect saved source and the full error before attributing a failure to transfer.
- [ ] One successful `create_file` call (21,729 bytes) was followed by the agent saying the file was garbled. That specific file's returned success did not prove its contents were valid; keep checking actual file contents and syntax after writes. Do not assume a transfer bug without evidence.
- [ ] Qwen4 once emitted two `view_image` tool calls in one response: the first valid call returned image content, while the second call had malformed JSON and was retryable. Focused direct API checks returned valid native tool calls, so this is intermittent and remains under observation.
- [x] The first terminal issue was a reset-only call omitting required `command`; later live events also showed malformed nonempty terminal JSON. The SDK repair now patches both supported parser layouts. Empty polls and reset-only calls get a required command; Python dict literals and valid terminal JSON wrapped in extra text are recovered. Irrecoverable terminal payloads become a fixed harmless `printf` message saying no requested command ran and asking for valid JSON. The live SDK accepted empty, reset-only, and malformed calls as `TerminalAction`s; the fallback message executed as expected. Other tools continue through the SDK's strict JSON parser.
- [x] A live MCP round trip from the OpenHands container read a temporary host-created file with numbered lines and returned real PNG `ImageContent` for a host-created image through `local-file-edit`. The test used the shared host workspace path and removed both fixtures afterward.
- [x] The agent claimed the Blender file could not be edited because it was owned by UID 10001. The current Porsche files are UID/GID 1000; a fresh live MCP save as UID 10001 produced a `.blend` owned by UID 10001, group 1000, mode 0664, with group write enabled. A live MCP render returned valid PNG `ImageContent`. The prompt now directs the agent to inspect actual group permissions and tool errors rather than copying solely because of UID 10001.
- [x] `configure-openhands-defaults.sh` initially posted an agent-profile payload to the LLM-profile endpoint (HTTP 422). The 3D Design Studio profile now uses `/api/agent-profiles`; rerunning the script updated the default and selectable profiles without the 422.
- [x] MCP setup previously lacked the Sequential Thinking binary in the running image. The rebuilt image contains its entrypoint, and MCP setup now exits successfully with `sequentialthinking` registered.
- [x] The final image was rebuilt, only OpenHands was restarted, and the live health, model-selector asset, MCP registration, terminal normalization, Blender save permissions, and render image content were checked. After the repeated malformed-JSON report, the terminal fallback was rebuilt and redeployed; live parser/schema checks passed.
- [x] The latest screenshot's conversation was still in `error` and last updated at 22:22:04 UTC, before the patched OpenHands container started at 22:23:39 UTC. The running SDK now converts malformed terminal payloads into a harmless retry-feedback command; live checks construct valid `TerminalAction` objects for empty, malformed, reset-only, and Python-dict inputs, and the focused parser/installer suite passes (8 tests).
- [ ] Verify a new Qwen-generated terminal call after the deployment. The screenshot is from the pre-deployment conversation, so it does not show whether the live fix has received and repaired a fresh malformed model call.
- [ ] An earlier Qwen response included a second malformed `view_image` call after a valid image call. Direct image delivery works, but the intermittent malformed duplicate call remains tracked until reproduced or ruled out with a Qwen conversation.
