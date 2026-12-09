"""Version-checked, idempotent patches for the Canvas launch boundary."""
import hashlib

EXPECTED_CONDENSER_METHOD_SHA256 = "20eca66dedb33d484dde3315eec5dd7448c52330d98cb30681fb5429f4b85402"
WRAPPER = '''
def launch_source(request, stores, cipher):
    from .local_execution import apply_launch_overrides
    return apply_launch_overrides(_launch_source(request, stores, cipher), request)

'''


def patch_launch_source(source):
    if 'from .local_execution import apply_launch_overrides' in source:
        return source
    if 'def launch_source(' not in source or '\ndef request_secrets(' not in source or 'def _launch_source(' in source:
        raise ValueError('Unsupported OpenHands launch.py layout')
    source = source.replace('def launch_source(', 'def _launch_source(', 1)
    return source.replace('\ndef request_secrets(', '\n' + WRAPPER + 'def request_secrets(', 1)


def patch_entrypoint(source):
    # The stock executable is frozen and ignores changes to site-packages.
    # Run the installed, version-pinned Python server that the hook patches.
    before = '  openhands-agent-server --port "$AGENT_SERVER_PORT"'
    after = '  python -m openhands.agent_server --port "$AGENT_SERVER_PORT"'
    if after in source:
        return source
    if source.count(before) != 1:
        raise ValueError('Unsupported Canvas agent-server entrypoint layout')
    return source.replace(before, after, 1)


def patch_condenser_context_switch(source):
    """Keep a same-model summary condenser in sync when a conversation changes context.

    OpenHands gives its summarizing condenser ``stream=False`` and can leave
    it on an older context variant after a prior ``switch_llm``. The SDK's
    default full-config equality check then treats it as a different model.
    Match the same model/config while ignoring context and streaming, retain
    the condenser's non-streaming behavior, and leave a genuinely separate
    condenser model untouched.
    """
    marker = "    def _condenser_for_switched_llm("
    next_method = "\n    def _reject_llm_switch_on_acp("
    if "# LocalLLM: sync same-model condenser context" in source:
        return source
    start = source.find(marker)
    end = source.find(next_method, start + len(marker)) if start >= 0 else -1
    if start < 0 or end < 0:
        raise ValueError("Unsupported OpenHands LocalConversation condenser switch layout")
    upstream_method = source[start:end]
    if hashlib.sha256(upstream_method.encode("utf-8")).hexdigest() != EXPECTED_CONDENSER_METHOD_SHA256:
        raise ValueError("Upstream _condenser_for_switched_llm changed; re-verify the LocalLLM condenser patch")
    replacement = '''    def _condenser_for_switched_llm(
        self,
        current_llm: LLM,
        new_llm: LLM,
    ) -> CondenserBase | None:
        condenser = self.agent.condenser
        if not isinstance(condenser, LLMSummarizingCondenser):
            return condenser

        current_config = current_llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id", "stream", "max_input_tokens"},
        )
        condenser_config = condenser.llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id", "stream", "max_input_tokens"},
        )
        # A resumed conversation can retain a condenser created before a
        # context switch. In that case it has the same model and endpoint but
        # may have no API key even though the active LLM has one. Credentials
        # are refreshed from new_llm below; they must not prevent identifying
        # the condenser as the same local model.
        current_config.pop("api_key", None)
        condenser_config.pop("api_key", None)
        current_model = current_config.get("model", "")
        condenser_model = condenser_config.get("model", "")

        def without_context_variant(model: str) -> str:
            prefix, separator, context_size = model.rpartition("-ctx")
            return prefix if separator and context_size.isdigit() else model

        same_model = without_context_variant(current_model) == without_context_variant(condenser_model)
        current_config["model"] = without_context_variant(current_model)
        condenser_config["model"] = without_context_variant(condenser_model)
        if not same_model or condenser_config != current_config:
            return condenser

        # Use the new context/model/credentials/effort, while retaining the
        # condenser's own usage bucket and its intentional non-streaming mode.
        condenser_llm = condenser.llm.model_copy(update={
            **new_llm.model_dump(mode="python", exclude={"usage_id", "stream"}),
            "usage_id": condenser.llm.usage_id,
            "stream": condenser.llm.stream,
        })
        updates = {"llm": condenser_llm}
        if new_llm.max_input_tokens:
            updates["max_tokens"] = int(new_llm.max_input_tokens * 0.8)
        return condenser.model_copy(update=updates)
'''
    replacement = replacement.replace(
        "    def _condenser_for_switched_llm(\n",
        "    # LocalLLM: sync same-model condenser context\n    def _condenser_for_switched_llm(\n",
        1,
    )
    return source[:start] + replacement + source[end:]


def patch_stuck_detector(source):
    """Install number-normalized and similarity-based loop comparisons."""
    marker = "# LocalLLM: install fuzzy stuck detection"
    if marker in source:
        return source
    if (
        "class StuckDetector:" not in source
        or "def _event_eq(" not in source
        or "def _is_stuck_repeating_action_observation(" not in source
    ):
        raise ValueError("Unsupported OpenHands SDK StuckDetector layout")
    return source.rstrip() + '''


# LocalLLM: install fuzzy stuck detection
from openhands.agent_server.fuzzy_stuck import install_fuzzy_stuck_detection

install_fuzzy_stuck_detection(StuckDetector)
'''


def patch_stuck_observation_nudge(source):
    """Give the model one chance to change approach before a fuzzy loop stops it."""
    marker = "# LocalLLM: nudge on fuzzy action-observation loops"
    if marker in source:
        return source
    method = "    def _check_stuck_or_nudge(self) -> bool:\n"
    guard = "        if not self._stuck_detector:\n            return False\n"
    if source.count(method) != 1 or source.count(guard) != 1:
        raise ValueError("Unsupported OpenHands LocalConversation stuck-check layout")
    nudge = '''        # LocalLLM: nudge on fuzzy action-observation loops
        observation_nudge = self._stuck_detector.get_action_observation_nudge()
        if observation_nudge is not None:
            self._on_event(
                MessageEvent(
                    source="environment",
                    llm_message=Message(role="user", content=[TextContent(text=observation_nudge)]),
                )
            )
            return False

'''
    return source.replace(guard, guard + nudge, 1)


def patch_event_service_mcp_lifecycle(source):
    """Close this conversation's MCP stdio transports between agent runs.

    OpenHands intentionally keeps paused/finished conversations resident so
    they can be resumed. Its normal EventService.close() cleanup therefore
    does not run when an agent pauses or finishes a turn, which leaves every
    conversation's stdio MCP children alive. Suspend only clients owned by
    this EventService after its run has fully settled. The MCPClient remains
    reusable and reconnects on the next tool call, so concurrent conversations
    still get independent servers while idle ones consume no processes.
    """
    marker = "# LocalLLM: suspend per-conversation MCP stdio transports"
    close_marker = "# LocalLLM: close per-conversation MCP transports"
    run_patch_present = marker in source
    if run_patch_present and close_marker in source:
        return source

    run_anchor = "    async def run(\n"
    task_anchor = "            # Create task but don't await it - runs in background\n"
    close_anchor = "        if self._conversation:\n            await self.run_state_op(self._conversation.close)\n"
    if (
        source.count(close_anchor) != 1
        or (
            not run_patch_present
            and (source.count(run_anchor) != 1 or source.count(task_anchor) != 1)
        )
    ):
        raise ValueError("Unsupported OpenHands EventService run lifecycle layout")

    helper = '''    # LocalLLM: suspend per-conversation MCP stdio transports
    async def _suspend_mcp_transports_if_idle(self) -> None:
        async with self._run_lock:
            if self._closing or self._conversation is None:
                return
            if self._run_task is not None and not self._run_task.done():
                return
            from .mcp_lifecycle import suspend_conversation_mcp_transports

            await suspend_conversation_mcp_transports(self._conversation)

'''
    if not run_patch_present:
        source = source.replace(run_anchor, helper + run_anchor, 1)

    run_finally_hook = '''                    # LocalLLM: release this run's idle MCP children without
                    # affecting a different conversation or an automatically
                    # re-armed run. MCP clients reconnect lazily on next use.
                    if self._run_task is None:
                        if worker is not None and not worker.done():
                            worker.add_done_callback(
                                lambda _: asyncio.create_task(
                                    self._suspend_mcp_transports_if_idle()
                                )
                            )
                        else:
                            with suppress(Exception):
                                await self._suspend_mcp_transports_if_idle()

'''
    if not run_patch_present:
        if source.count(task_anchor) != 1:
            raise ValueError("OpenHands EventService run anchor changed during patch")
        source = source.replace(task_anchor, run_finally_hook + task_anchor, 1)
    close_hook = '''        if self._conversation:
            # LocalLLM: close per-conversation MCP transports during teardown.
            # Run completion normally suspends these already; this also covers
            # deletion/shutdown paths and never reaches another conversation.
            from .mcp_lifecycle import close_conversation_mcp_clients

            with suppress(Exception):
                await close_conversation_mcp_clients(self._conversation)
            await self.run_state_op(self._conversation.close)
'''
    if source.count(close_anchor) != 1:
        raise ValueError("OpenHands EventService close anchor changed during patch")
    source = source.replace(close_anchor, close_hook, 1)
    return source


def patch_unlimited_conversation_iterations(source):
    """Remove the per-run iteration ceiling for new and resumed conversations.

    The public API requires a positive integer, so the largest integer exactly
    representable by the JavaScript launcher is used as an effectively
    unlimited value. This also overrides limits persisted by older sessions.
    """
    marker = "# LocalLLM: disable the per-run iteration ceiling"
    if marker in source:
        return source
    anchor = "            max_iteration_per_run=self.stored.max_iterations,\n"
    if source.count(anchor) != 1:
        raise ValueError("Unsupported OpenHands EventService iteration-limit layout")
    replacement = (
        "            # LocalLLM: disable the per-run iteration ceiling\n"
        "            max_iteration_per_run=9_007_199_254_740_991,\n"
    )
    return source.replace(anchor, replacement, 1)


def patch_conversation_router_workspace_switch(source):
    """Expose the same-chat workspace switch through the agent-server API."""
    marker = "# LocalLLM: switch a conversation workspace"
    anchor = '@conversation_router.patch(\n    "/{conversation_id}", responses=error_responses({NotFound: "Item not found"})\n)'
    if marker in source:
        return source
    if source.count(anchor) != 1:
        raise ValueError("Unsupported OpenHands conversation-router layout")
    route = '''# LocalLLM: switch a conversation workspace
from openhands.agent_server.dependencies import get_workspaces_store

@conversation_router.post(
    "/{conversation_id}/switch_workspace",
    responses=error_responses(
        {Conflict: "Pause the agent before changing its workspace", NotFound: "Conversation not found"}
    ),
)
async def switch_conversation_workspace_route(
    conversation_id: UUID,
    working_dir: str = Body(..., embed=True),
    conversation_service: ConversationService = Depends(get_conversation_service),
    workspace_store=Depends(get_workspaces_store),
):
    """Switch an idle conversation to one of the configured mounted workspaces."""
    from .workspace_switch import (
        WorkspaceSwitchBusy,
        switch_conversation_workspace,
    )
    from openhands.agent_server.persistence import run_store

    try:
        persisted = await run_store(workspace_store.load)
        registered_workspaces = [
            item.path for item in persisted.workspaces
        ] if persisted is not None else []
        applied = await switch_conversation_workspace(
            conversation_service, conversation_id, working_dir, registered_workspaces
        )
    except WorkspaceSwitchBusy as exc:
        raise Conflict(str(exc)) from exc
    except ValueError as exc:
        raise Invalid(str(exc)) from exc
    if applied is None:
        raise NotFound()
    return {"success": True, "working_dir": applied}


'''
    return source.replace(anchor, route + anchor, 1)
