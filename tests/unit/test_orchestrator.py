import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from tests.support import load_repo_module

o = load_repo_module("orchestrator_under_test", "services", "agent-orchestrator", "orchestrator.py")
PLAN={'steps':[{'objective':'first','acceptance':'tested first'},{'objective':'second','acceptance':'tested second'}]}
PASS={'decision':'pass','reason':'observed','next_instruction':''}

class OrchestratorTests(unittest.TestCase):
    def test_active_agent_profile_comes_from_settings(self):
        with patch.object(o,'get',return_value={'active_agent_profile_id':'active'}) as get:
            self.assertEqual(o.profile_id(),'active')
        self.assertTrue(get.call_args.args[0].endswith('/settings'))

    def test_profile_id_requires_an_active_profile(self):
        with patch.object(o, 'get', return_value={}):
            with self.assertRaisesRegex(RuntimeError, 'Select an OpenHands agent profile'):
                o.profile_id()

    def test_http_helpers_send_json_and_decode_responses(self):
        response_body = json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode()
        response = MagicMock()
        response.__enter__.return_value.read.return_value = response_body
        with patch.object(o.urllib.request, "urlopen", return_value=response) as urlopen, \
             patch.object(o, "LLM_KEY", ""):
            self.assertEqual(o.post("http://example/post", {"value": 3}), json.loads(response_body))
            request = urlopen.call_args.args[0]
            self.assertEqual(request.method, "POST")
            self.assertEqual(json.loads(request.data), {"value": 3})
            self.assertEqual(o.get("http://example/get"), json.loads(response_body))
            self.assertEqual(o.llm_json("system", "prompt"), {"ok": True})
        self.assertEqual(urlopen.call_args.args[0].get_header("Authorization"), "Bearer ")
    def test_isolated_worker_and_current_head(self):
        with patch.object(o,'profile_id',return_value='profile'),patch.object(o,'post',return_value={'id':'worker'}) as post:
            o.start_worker('task','docker')
        payload=post.call_args.args[1]
        self.assertTrue(payload['worktree']);self.assertEqual(payload['worktree_options'],{'base':'head'})
        with self.assertRaises(ValueError):o.run('task',mode='wsl')
        with patch.object(o, "profile_id", return_value="profile"):
            with self.assertRaisesRegex(ValueError, "Isolated orchestration requires Docker"):
                o.start_worker("task", "wsl")

    def test_step_validation_rejects_malformed_plans(self):
        for plan in (None, {}, {"steps": []}, {"steps": [{"objective": "one", "acceptance": "done"}]},
                     {"steps": [{"objective": " ", "acceptance": "done"}, {"objective": "two", "acceptance": "done"}]}):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                o.validate_steps(plan)
        self.assertEqual(len(o.validate_steps(PLAN)), 2)

    def test_worker_finishes_with_event_evidence_and_response(self):
        with patch.object(o, "get", side_effect=[
            {"execution_status": "finished"}, {"events": [1]}, {"response": "accepted"}
        ]) as get, patch.object(o.time, "monotonic", return_value=1):
            status, answer, events = o.wait_worker("worker", "docker", timeout=10)
        self.assertEqual((status, answer, events), ("finished", "accepted", {"events": [1]}))
        self.assertEqual(get.call_count, 3)

    def test_worker_waits_while_active_then_collects_results(self):
        statuses = [
            {"execution_status": "running"},
            {"execution_status": "finished"},
            {"events": ["tool call"]},
            {"response": "finished"},
        ]
        with patch.object(o, "get", side_effect=statuses) as get, \
             patch.object(o.time, "monotonic", side_effect=[0, 0, 1]), \
             patch.object(o.time, "sleep") as sleep:
            result = o.wait_worker("worker", "docker", timeout=5)
        self.assertEqual(result, ("finished", "finished", {"events": ["tool call"]}))
        sleep.assert_called_once_with(2)
        self.assertEqual(get.call_count, 4)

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

    def test_run_validates_inputs_and_completed_resume_returns_checkpoint(self):
        with self.assertRaises(ValueError):
            o.run("task", mode="wsl")
        with self.assertRaisesRegex(ValueError, "max_reviews"):
            o.run("task", max_reviews=0)
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)):
            with self.assertRaisesRegex(ValueError, "Supply a goal"):
                o.run()
            task_id = "c3db2f80-3655-45dd-82a8-bca2f18dd89d"
            record = {"id": task_id, "goal": "goal", "status": "complete"}
            (Path(tmp) / f"{task_id}.json").write_text(json.dumps(record))
            self.assertEqual(o.run(resume=task_id), record)
            record["status"] = "working"
            (Path(tmp) / f"{task_id}.json").write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "Cannot change the goal"):
                o.run(goal="different", resume=task_id)

    def test_run_lock_contention_fails_without_starting_work(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o.fcntl, "flock", side_effect=BlockingIOError):
            with self.assertRaisesRegex(RuntimeError, "already running"):
                o.run("task")

    def test_revise_once_then_passes_the_step(self):
        revise = {"decision": "revise", "reason": "add the edge case", "next_instruction": "cover zero"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o, "start_worker", side_effect=[{"id": "one"}, {"id": "two"}, {"id": "three"}]) as start, \
             patch.object(o, "wait_worker", return_value=("finished", "evidence", {})), \
             patch.object(o, "llm_json", side_effect=[PLAN, revise, PASS, PASS]):
            result = o.run("task")
        self.assertEqual(result["status"], "complete")
        self.assertEqual(start.call_count, 3)
        self.assertNotIn("next_instruction", result)

    def test_blocked_and_invalid_reviews_do_not_advance_steps(self):
        blocked = {"decision": "blocked", "reason": "missing evidence"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o, "start_worker", return_value={"id": "worker"}), \
             patch.object(o, "wait_worker", return_value=("finished", "report", {})), \
             patch.object(o, "llm_json", side_effect=[PLAN, blocked]):
            result = o.run("task")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["step_index"], 0)

        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o, "start_worker", return_value={"id": "worker"}), \
             patch.object(o, "wait_worker", return_value=("finished", "report", {})), \
             patch.object(o, "llm_json", side_effect=[PLAN, {"decision": "invalid"}]), \
             patch.object(o, "post") as pause:
            with self.assertRaisesRegex(ValueError, "invalid decision"):
                o.run("task")
            pause.assert_called_once()

    def test_interrupted_worker_is_paused_and_pause_failure_is_recorded(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o, "start_worker", return_value={"id": "worker"}), \
             patch.object(o, "wait_worker", side_effect=KeyboardInterrupt), \
             patch.object(o, "llm_json", return_value=PLAN), \
             patch.object(o, "post", side_effect=RuntimeError("offline")):
            with self.assertRaises(KeyboardInterrupt):
                o.run("task")
            record = json.loads(next(Path(tmp).glob("*.json")).read_text())
        self.assertEqual(record["status"], "interrupted")
        self.assertTrue(record["pause_failed"])

    def test_worker_start_failure_saves_checkpoint_without_pausing_a_worker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, "STATE", Path(tmp)), \
             patch.object(o, "llm_json", return_value=PLAN), \
             patch.object(o, "start_worker", side_effect=RuntimeError("worker unavailable")), \
             patch.object(o, "post") as pause:
            with self.assertRaisesRegex(RuntimeError, "worker unavailable"):
                o.run("task")
            record = json.loads(next(Path(tmp).glob("*.json")).read_text())
        self.assertEqual(record["status"], "interrupted")
        self.assertEqual(record["error_type"], "RuntimeError")
        self.assertIsNone(record["active_worker"])
        pause.assert_not_called()

if __name__=='__main__':unittest.main()
