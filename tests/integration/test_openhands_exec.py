import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tests.support import REPO_ROOT, load_repo_module

SCRIPT=REPO_ROOT/'scripts/openhands-exec'
exec_module=load_repo_module('openhands_exec_unit','scripts','openhands-exec')
class ExecutionTests(unittest.TestCase):
 def test_large_output_retained_beyond_preview_and_retrievable(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=subprocess.run([sys.executable,str(SCRIPT),'--state-dir',tmp,'--',sys.executable,'-c','print("\\n".join(str(i) for i in range(10000)))'],capture_output=True,text=True,check=True)
   report=json.loads(r.stdout);self.assertGreater(report['artifacts']['stdout']['bytes'],40000);self.assertLess(len(report['stdout_preview']),3001)
   result=subprocess.run([sys.executable,str(SCRIPT),'--state-dir',tmp,'--read',report['execution_id'],'--artifact',report['artifacts']['stdout']['sha256'],'--start-line','9998','--lines','3'],capture_output=True,text=True,check=True)
   self.assertEqual(result.stdout,'9997\n9998\n9999\n')

 def test_timeout_keeps_metadata_and_reaps_owned_child(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=subprocess.run([sys.executable,str(SCRIPT),'--state-dir',tmp,'--timeout','.2','--',sys.executable,'-c','import time;print("started",flush=True);time.sleep(30)'],capture_output=True,text=True,timeout=5)
   self.assertEqual(r.returncode,124);report=json.loads(r.stdout);self.assertTrue(report['timeout']);self.assertIn('started',report['stdout_preview'])

 def test_missing_executable_still_records_failure(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=subprocess.run([sys.executable,str(SCRIPT),'--state-dir',tmp,'--','/missing/executable'],capture_output=True,text=True)
   self.assertEqual(r.returncode,127);self.assertEqual(json.loads(r.stdout)['exit_code'],127)

 def test_read_rejects_missing_artifacts_with_cli_error(self):
  with tempfile.TemporaryDirectory() as tmp:
   session='84d4a197-3d47-416b-861a-a700f2952100'
   r=subprocess.run([sys.executable,str(SCRIPT),'--state-dir',tmp,'--read',session,'--artifact','0'*64],capture_output=True,text=True)
   self.assertEqual(r.returncode,2)
   self.assertIn('no such file',r.stderr.lower())

 def test_interrupted_dead_child_is_tolerated_and_reported(self):
  with tempfile.TemporaryDirectory() as tmp:
   handlers={}
   class ExitedProcess:
    pid=987654
    def wait(self,timeout=None):
     handlers[exec_module.signal.SIGINT](exec_module.signal.SIGINT,None)
     return -15
   def register(signal_number,handler):
    handlers[signal_number]=handler
    return None
   with patch.object(exec_module.sys,'argv',['openhands-exec','--state-dir',tmp,'--','command']), \
        patch.object(exec_module.subprocess,'Popen',return_value=ExitedProcess()), \
        patch.object(exec_module.signal,'signal',side_effect=register), \
        patch.object(exec_module.os,'killpg',side_effect=ProcessLookupError):
    result=exec_module.main()
   self.assertEqual(result,130)

 def test_timeout_escalates_to_kill_when_child_ignores_termination(self):
  class StubbornProcess:
   pid=987654
   def __init__(self):self.wait_calls=[]
   def wait(self,timeout=None):
    self.wait_calls.append(timeout)
    if timeout in (.2,2):raise exec_module.subprocess.TimeoutExpired('command',timeout)
    return -9
  with tempfile.TemporaryDirectory() as tmp:
   process=StubbornProcess();handlers={}
   ticks=[100,101]
   def monotonic():return ticks.pop(0) if ticks else 102
   def register(signal_number,handler):
    handlers[signal_number]=handler
    return None
   with patch.object(exec_module.sys,'argv',['openhands-exec','--state-dir',tmp,'--timeout','.5','--','command']), \
        patch.object(exec_module.subprocess,'Popen',return_value=process), \
        patch.object(exec_module.signal,'signal',side_effect=register), \
        patch.object(exec_module.time,'monotonic',side_effect=monotonic), \
        patch.object(exec_module.os,'killpg') as killpg:
    result=exec_module.main()
   self.assertEqual(result,124)
   self.assertEqual(process.wait_calls,[.2,2,None])
   self.assertEqual(killpg.call_count,3)

 def test_timeout_poll_can_expire_before_command_deadline(self):
  class FinishingProcess:
   pid=987654
   def __init__(self):self.wait_calls=[]
   def wait(self,timeout=None):
    self.wait_calls.append(timeout)
    if timeout==.2 and self.wait_calls.count(.2)==1:
     raise exec_module.subprocess.TimeoutExpired('command',timeout)
    return 0
  with tempfile.TemporaryDirectory() as tmp:
   process=FinishingProcess()
   ticks=[100,100.1]
   def monotonic():return ticks.pop(0) if ticks else 100.2
   with patch.object(exec_module.sys,'argv',['openhands-exec','--state-dir',tmp,'--timeout','1','--','command']), \
        patch.object(exec_module.subprocess,'Popen',return_value=process), \
        patch.object(exec_module.signal,'signal',return_value=None), \
        patch.object(exec_module.time,'monotonic',side_effect=monotonic), \
        patch.object(exec_module.os,'killpg'):
    result=exec_module.main()
   self.assertEqual(result,0)
   self.assertEqual(process.wait_calls,[.2,.2])

 def test_spawn_failure_signal_handler_handles_missing_process(self):
  with tempfile.TemporaryDirectory() as tmp:
   handlers={}
   def register(signal_number,handler):
    handlers[signal_number]=handler
    return None
   def fail_to_spawn(*_args,**_kwargs):
    handlers[exec_module.signal.SIGTERM](exec_module.signal.SIGTERM,None)
    raise OSError('missing executable')
   ticks=[100]
   def monotonic():return ticks.pop(0) if ticks else 100.1
   with patch.object(exec_module.sys,'argv',['openhands-exec','--state-dir',tmp,'--','command']), \
        patch.object(exec_module.subprocess,'Popen',side_effect=fail_to_spawn), \
        patch.object(exec_module.signal,'signal',side_effect=register), \
        patch.object(exec_module.time,'monotonic',side_effect=monotonic):
    result=exec_module.main()
   self.assertEqual(result,130)
if __name__=='__main__':unittest.main()
