import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('orchestrator_under_test',Path(__file__).resolve().parents[1]/'services/agent-orchestrator/orchestrator.py')
o=importlib.util.module_from_spec(spec);spec.loader.exec_module(o)
PLAN={'steps':[{'objective':'first','acceptance':'tested first'},{'objective':'second','acceptance':'tested second'}]}
PASS={'decision':'pass','reason':'observed','next_instruction':''}

class OrchestratorTests(unittest.TestCase):
    def test_active_agent_profile_comes_from_settings(self):
        with patch.object(o,'get',return_value={'active_agent_profile_id':'active'}) as get:
            self.assertEqual(o.profile_id(),'active')
        self.assertTrue(get.call_args.args[0].endswith('/settings'))
    def test_isolated_worker_and_current_head(self):
        with patch.object(o,'profile_id',return_value='profile'),patch.object(o,'post',return_value={'id':'worker'}) as post:
            o.start_worker('task','docker')
        payload=post.call_args.args[1]
        self.assertTrue(payload['worktree']);self.assertEqual(payload['worktree_options'],{'base':'head'})
        with self.assertRaises(ValueError):o.run('task',mode='wsl')

    def test_resume_reuses_checkpointed_worker_and_does_not_replan(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(o,'STATE',Path(tmp)),patch.object(o,'start_worker',side_effect=[{'id':'one'},{'id':'two'}]) as start,patch.object(o,'post'),patch.object(o,'llm_json',side_effect=[PLAN,PASS,PASS]) as llm:
            with patch.object(o,'wait_worker',side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):o.run('task')
            record=json.loads(next(Path(tmp).glob('*.json')).read_text())
            self.assertEqual(record['active_worker'],'one')
            with patch.object(o,'wait_worker',return_value=('finished','evidence',{})):
                result=o.run(resume=record['id'])
            self.assertEqual(result['status'],'complete');self.assertEqual(start.call_count,2)
            self.assertEqual(llm.call_count,3)

    def test_review_budget_is_a_hard_limit(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(o,'STATE',Path(tmp)),patch.object(o,'start_worker',return_value={'id':'one'}) as start,patch.object(o,'wait_worker',return_value=('finished','',{})),patch.object(o,'llm_json',side_effect=[PLAN,PASS]):
            result=o.run('task',max_reviews=1)
        self.assertEqual(result['status'],'blocked');self.assertEqual(len(result['reviews']),1);self.assertEqual(start.call_count,1)

    def test_nonfinished_worker_never_passes_review(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(o,'STATE',Path(tmp)),patch.object(o,'start_worker',return_value={'id':'one'}),patch.object(o,'wait_worker',return_value=('error','',{})),patch.object(o,'llm_json',return_value=PLAN) as llm:
            result=o.run('task')
        self.assertEqual(result['status'],'blocked');self.assertEqual(llm.call_count,1)

    def test_timeout_pauses_remote_worker(self):
        with patch.object(o,'post') as pause:
            result=o.wait_worker('cid','docker',timeout=0)
        self.assertEqual(result[0],'timeout');self.assertIn('/cid/pause',pause.call_args.args[0])

if __name__=='__main__':unittest.main()
