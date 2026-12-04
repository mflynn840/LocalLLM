import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('runtime_helpers', ROOT/'services/openhands/openhands_runtime.py')
runtime = importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)

class RuntimeTests(unittest.TestCase):
    def test_repair_budget_recovers_then_pauses_once_after_repeated_rejections(self):
        budget=runtime.RepairBudget(limit=3)
        pauses=[];budget.pause=lambda:pauses.append(True)
        error=type('AgentErrorEvent',(),{})()
        success=type('ObservationEvent',(),{'observation':SimpleNamespace(is_error=False)})()
        budget(error);budget(error);budget(success)
        self.assertEqual(budget.consecutive,0)
        for _ in range(5):budget(error)
        self.assertTrue(budget.exhausted);self.assertEqual(pauses,[True])
    def test_artifact_survives_reopen_and_is_bounded_and_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            journal=runtime.EvidenceJournal(directory,secrets=['private-credential'],threshold=20)
            observation='token=private-credential\n'+'public line\n'*100
            event=SimpleNamespace(id=uuid4(),tool_name='terminal',tool_call_id='one',observation=observation)
            journal(event)
            row=json.loads((directory/'events.jsonl').read_text())
            self.assertNotIn('credential',json.dumps(row))
            restored=runtime.EvidenceJournal(directory)
            content=restored.read(row['sha256'],1,3)
            self.assertNotIn('private-credential',content)
            self.assertIn('[REDACTED]',content)
            self.assertEqual(len(content.splitlines()),3)
            self.assertEqual((directory/'artifacts'/row['artifact']).stat().st_mode&0o777,0o600)
            with self.assertRaises(ValueError):restored.read('../secret')

    def test_exclusive_session_lock_releases_after_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);cid=uuid4()
            with runtime.session_lock(root,cid):
                with self.assertRaises(RuntimeError):
                    with runtime.session_lock(root,cid):pass
            with runtime.session_lock(root,cid):pass

    def test_checkpoint_replacement_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'state.json'
            runtime.atomic_json(p,{'step':1});runtime.atomic_json(p,{'step':2})
            self.assertEqual(json.loads(p.read_text()),{'step':2})
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertEqual(len(list(Path(tmp).iterdir())),1)

if __name__=='__main__':unittest.main()
