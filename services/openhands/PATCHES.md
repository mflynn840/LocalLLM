---
noteId: "62239dc0f1d711f1a8dbef37b03ca7dd"
tags: []

---

# OpenHands Canvas patches

The image is based on `ghcr.io/openhands/agent-canvas:1.43.0` (SDK 1.63.1), pinned by digest in the Dockerfile. These adaptations are applied during image build by `install-execution-mode.py`; unsupported source layouts fail the build.

| Patch | Upstream target | Why it exists | Removal condition |
|---|---|---|---|
| `patch_launch_source` | `openhands/agent_server/launch.py`, `launch_source` | Routes launch requests through local context, mode, tool, and SSH policy. | Replace when a supported upstream launch hook can express all local policies. |
| `patch_entrypoint` | Canvas `entrypoint.sh` | Starts the installed Python agent server so the patched package code is actually imported instead of the frozen executable. | Remove when upstream provides an equivalent supported Python startup hook or ships the required behavior. |
| `patch_condenser_context_switch` | `openhands/sdk/conversation/impl/local_conversation.py`, `_condenser_for_switched_llm` | Keeps a same-model summarizing condenser aligned with the selected context while preserving its non-streaming mode. The original method body is SHA-256 guarded against the exact 1.43.0 source. | Remove after upstream handles context variants and the local regression tests pass without replacement. Recompute and review the guard on every Canvas upgrade. |
| `patch_event_service_mcp_lifecycle` | `openhands/agent_server/event_service.py`, run and close lifecycle | Suspends idle per-conversation stdio MCP processes after a run while retaining reusable clients. | Remove when upstream releases equivalent per-conversation cleanup and the MCP lifecycle tests pass without this patch. |
| Qwen vision capability insertion | `openhands/sdk/llm/utils/model_features.py` | Marks the configured Qwen4 Heretic alias as vision-capable. | Remove when the pinned OpenHands/LiteLLM capability catalog recognizes the local alias without an override. |
| Terminal description field | `openhands/tools/terminal/definition.py` | Accepts an optional agent-supplied command label while executing only the `command` field. | Remove when the upstream terminal action accepts this compatible field and its schema tests pass. |
| Tool argument recovery | `openhands/sdk/agent/agent.py` | Recovers only unambiguous malformed local-model tool argument objects; valid JSON remains unchanged. | Remove after upstream or the served model eliminates malformed arguments and a replacement regression test covers that behavior. |
| File editor ownership and directory error | `openhands/tools/file_editor/editor.py` | Preserves shared-workspace group ownership and gives a safe correction when `create` targets an existing directory. | Remove when upstream supports the mounted workspace ownership contract and the file-editor integration tests pass without adaptation. |
| Local credential allowlist | `openhands/sdk/utils/command.py` | Prevents the SDK's command environment filter from stripping the local API credentials required by the agent. | Remove when the upstream command launcher preserves these configured credentials through a supported interface. |

`tests/unit/test_launch_patches.py` verifies the condenser source hash, idempotency, and fail-closed behavior. The OpenHands image CI job builds this Dockerfile and checks that both tool-argument modules are installed in the SDK package.
