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
- [x] Provide a workspace-bounded PNG/JPEG `view_image` MCP response containing real image pixels, and verify the built-in OpenHands `file_editor(command="view")` returns an `ImageContent` for a generated render.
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
- [ ] Rebuild OpenHands with the final changes, register the built-image MCP commands, then recreate only the OpenHands service once all pre-restart checks are green.
- [ ] After restart, verify OpenHands UI health, all three composer controls, model downloader, active-conversation context switch/readback, default visual instructions, CAD MCP tool list and a real MCP render/image-content round trip.

## Findings

- The original malformed terminal error came from an empty Qwen tool-argument string being decoded as JSON before it reached the empty-command poll behavior.
- Qwen4 Heretic reports vision support in the running OpenHands SDK. The built-in `file_editor` image path returns actual `ImageContent`; the earlier lack of render inspection was instruction/tool discovery, not absent Qwen vision.
- OpenHands' context-use meter is based on the most recently recorded model usage. Changing a conversation's LLM immediately changes its configured `max_input_tokens`; the displayed usage denominator refreshes on the next model reply. The custom selector now distinguishes the applied context from this historical usage sample and verifies the active conversation state after applying a change.
- The current OpenHands image predates the pending source changes. The live app has not yet been recreated so the active conversation and the user's current session are preserved until the new image/configuration is ready.
- No Blender or 3MF-maker MCP existed in the prior OpenHands settings. The workspace Blender build is 4.2.5; its registered operators do not include a native 3MF exporter, so the agent should export parts as STL/OBJ and use the dedicated 3MF package tool.
- OpenHands MCP protocol discovery succeeded against the running service for both source implementations: Blender exposes `blender_info`, `inspect_blend`, `run_blender_script`, `render_blend`; the 3MF maker exposes `create_3mf_from_meshes`, `inspect_3mf`, `repair_3mf_resource_ids`, `validate_3mf`.
- The CAD unit suite passed all 34 tests before the structured-manifest improvement. The next verification run must include that API change and the context-route readback check.
- Blender direct smoke test created a `.blend`, inspected a cube mesh, rendered a PNG, and returned a real `image/png` result. The 3MF maker's output passed the independent engineering-bench CAD evaluator.
- Existing `porsche911/porsche_911.3mf` (416,485 bytes) has 118 duplicated object/material resource IDs. The new tool repaired a temporary copy to unique resource IDs while preserving other ZIP entries; the original project file was not modified.
- Blender binary files remain local under `tools/blender-4.2.5-linux-x64/`; `.gitignore` now excludes this exact directory. The setup script's idempotent existing-install check passed without downloading another archive.

## Pre-restart verification

- [x] Python unit suite for CAD tools, CAD task selection, and OpenHands MCP registration: 34 passed before the structured manifest change.
- [x] OpenHands MCP discovery: all 8 Blender/3MF tools listed successfully by the running OpenHands API.
- [x] Node syntax and active-context route unit test: passed before the post-switch readback assertion was added; rerun with final source.
- [x] Shell syntax and Blender setup script idempotence: passed for the installed Blender 4.2.5 build.
- [ ] Rerun final CAD/config/context tests, Python and Node syntax checks, and `git diff --check`.
- [ ] Build `local-ai-openhands:1.43.0` successfully before container recreation.
