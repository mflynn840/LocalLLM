import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('launch_patches',Path(__file__).resolve().parents[1]/'services/openhands/launch_patches.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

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

 def test_unsupported_layout_fails_instead_of_silently_skipping_hook(self):
  with self.assertRaises(ValueError):m.patch_launch_source('def another_api(): pass\n')
  with self.assertRaises(ValueError):m.patch_entrypoint('unknown server startup command')

if __name__=='__main__':unittest.main()
