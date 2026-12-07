import unittest
from tests.support import load_repo_module

m = load_repo_module("launch_patches", "services", "openhands", "launch_patches.py")

class LaunchPatchTests(unittest.TestCase):
 def test_hook_is_idempotent_and_does_not_wrap_its_own_wrapper(self):
  original='def launch_source(request, stores, cipher):\n    return resolve(request)\n\ndef request_secrets(request, cipher):\n    return {}\n'
  first=m.patch_launch_source(original);second=m.patch_launch_source(first)
  self.assertEqual(first,second);self.assertEqual(first.count('def _launch_source('),1);self.assertEqual(first.count('def launch_source('),1)
  self.assertIn('apply_launch_overrides(_launch_source(request, stores, cipher)',first)

 def test_entrypoint_runs_python_instead_of_unpatched_frozen_executable(self):
  original='if command -v openhands-agent-server; then\n  openhands-agent-server --port "$AGENT_SERVER_PORT" --import-modules "$MODULES" &\nfi\n'
  result=m.patch_entrypoint(original)
  self.assertIn('python -m openhands.agent_server --port',result);self.assertIn('--import-modules "$MODULES" &',result)
  self.assertEqual(m.patch_entrypoint(result),result)

 def test_stuck_detector_installs_fuzzy_comparison_and_nudge_hook(self):
  detector = '''class StuckDetector:
    def _event_eq(self, event1, event2):
        return event1 == event2

    def _is_stuck_repeating_action_observation(self, last_actions, last_observations):
        return False
'''
  patched = m.patch_stuck_detector(detector)
  self.assertIn("install_fuzzy_stuck_detection(StuckDetector)", patched)
  self.assertEqual(m.patch_stuck_detector(patched), patched)
  compile(patched, "stuck_detector.py", "exec")

  conversation = '''class LocalConversation:
    def _check_stuck_or_nudge(self) -> bool:
        if not self._stuck_detector:
            return False
        nudge = self._stuck_detector.get_action_error_nudge()
        return nudge is not None
'''
  nudged = m.patch_stuck_observation_nudge(conversation)
  self.assertIn("get_action_observation_nudge()", nudged)
  self.assertIn("# LocalLLM: nudge on fuzzy action-observation loops", nudged)
  self.assertEqual(m.patch_stuck_observation_nudge(nudged), nudged)
  compile(nudged, "local_conversation.py", "exec")

 def test_legacy_terminal_hook_is_rejected(self):
  source = 'from .local_execution import apply_terminal_mode\nreturn apply_terminal_mode(value)\n'
  with self.assertRaises(ValueError):m.patch_launch_source(source)

 def test_context_switch_updates_same_model_condenser_but_keeps_nonstreaming(self):
  source = '''    def _condenser_for_switched_llm(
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
            exclude={"usage_id"},
        )
        condenser_config = condenser.llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id"},
        )
        if condenser_config != current_config:
            return condenser

        condenser_llm = new_llm.model_copy(
            update={"usage_id": condenser.llm.usage_id},
        )
        return condenser.model_copy(update={"llm": condenser_llm})

    def _reject_llm_switch_on_acp(self) -> None:
        pass
'''
  patched = m.patch_condenser_context_switch(source)
  self.assertIn('exclude={"usage_id", "stream", "max_input_tokens"}', patched)
  self.assertIn('without_context_variant(current_model) == without_context_variant(condenser_model)', patched)
  self.assertIn('"stream": condenser.llm.stream', patched)
  self.assertIn('updates["max_tokens"] = int(new_llm.max_input_tokens * 0.8)', patched)
  self.assertEqual(m.patch_condenser_context_switch(patched), patched)
  compile("class LocalConversation:\n" + patched, "local_conversation.py", "exec")

 def test_event_service_suspends_only_idle_run_mcp_clients(self):
  source = '''class EventService:
    async def run(
        self,
    ):
        async with self._run_lock:
            async def _run_and_publish():
                try:
                    pass
                finally:
                    if self._run_task is None:
                        self._run_task = None
            # Create task but don't await it - runs in background
            self._run_task = object()

    async def close(self):
        if self._conversation:
            await self.run_state_op(self._conversation.close)
'''
  patched = m.patch_event_service_mcp_lifecycle(source)
  self.assertIn("_suspend_mcp_transports_if_idle", patched)
  self.assertIn("close per-conversation MCP transports", patched)
  self.assertIn("await close_conversation_mcp_clients(self._conversation)", patched)
  self.assertIn("worker.add_done_callback", patched)
  self.assertIn("await self._suspend_mcp_transports_if_idle()", patched)
  self.assertEqual(m.patch_event_service_mcp_lifecycle(patched), patched)
  legacy_close = '''        if self._conversation:
            # LocalLLM: close per-conversation MCP transports during teardown.
            # Run completion normally suspends these already; this also covers
            # deletion/shutdown paths and never reaches another conversation.
            from .mcp_lifecycle import close_conversation_mcp_clients

            with suppress(Exception):
                await close_conversation_mcp_clients(self._conversation)
            await self.run_state_op(self._conversation.close)
'''
  legacy = patched.replace(legacy_close, "        if self._conversation:\n            await self.run_state_op(self._conversation.close)\n")
  upgraded = m.patch_event_service_mcp_lifecycle(legacy)
  self.assertEqual(upgraded.count("_suspend_mcp_transports_if_idle"), 3)
  self.assertIn("close per-conversation MCP transports", upgraded)
  compile(patched, "event_service.py", "exec")

 def test_unsupported_layout_fails_instead_of_silently_skipping_hook(self):
  with self.assertRaises(ValueError):m.patch_launch_source('def another_api(): pass\n')
  with self.assertRaises(ValueError):m.patch_entrypoint('unknown server startup command')
  with self.assertRaises(ValueError):m.patch_condenser_context_switch('class LocalConversation: pass\n')

 def test_condenser_patch_rejects_changed_upstream_body(self):
  source = '''    def _condenser_for_switched_llm(
        self,
        current_llm: LLM,
        new_llm: LLM,
    ) -> CondenserBase | None:
        return self.agent.condenser

    def _reject_llm_switch_on_acp(self) -> None:
        pass
'''
  with self.assertRaisesRegex(ValueError, "re-verify the LocalLLM condenser patch"):
   m.patch_condenser_context_switch(source)
  with self.assertRaises(ValueError):m.patch_event_service_mcp_lifecycle('class EventService: pass\n')

 def test_workspace_switch_route_is_idempotent_and_rejects_unsupported_layout(self):
  source = '''@conversation_router.patch(
    "/{conversation_id}", responses=error_responses({NotFound: "Item not found"})
)
async def update_conversation():
    pass
'''
  patched = m.patch_conversation_router_workspace_switch(source)
  self.assertIn("/{conversation_id}/switch_workspace", patched)
  self.assertIn("switch_conversation_workspace(", patched)
  self.assertEqual(m.patch_conversation_router_workspace_switch(patched), patched)
  compile(patched, "conversation_router.py", "exec")
  with self.assertRaises(ValueError):
   m.patch_conversation_router_workspace_switch("class Router: pass\n")

if __name__=='__main__':unittest.main()
