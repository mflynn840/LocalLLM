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

 def test_legacy_terminal_hook_is_upgraded(self):
  source = 'from .local_execution import apply_terminal_mode\nreturn apply_terminal_mode(value)\n'
  patched = m.patch_launch_source(source)
  self.assertIn('from .local_execution import apply_launch_overrides', patched)
  self.assertIn('return apply_launch_overrides(value)', patched)

 def test_context_switch_updates_same_model_condenser_but_keeps_nonstreaming(self):
  source = '''    def _condenser_for_switched_llm(
        self,
        current_llm: LLM,
        new_llm: LLM,
    ) -> CondenserBase | None:
        condenser = self.agent.condenser
        return condenser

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

 def test_unsupported_layout_fails_instead_of_silently_skipping_hook(self):
  with self.assertRaises(ValueError):m.patch_launch_source('def another_api(): pass\n')
  with self.assertRaises(ValueError):m.patch_entrypoint('unknown server startup command')
  with self.assertRaises(ValueError):m.patch_condenser_context_switch('class LocalConversation: pass\n')

if __name__=='__main__':unittest.main()
