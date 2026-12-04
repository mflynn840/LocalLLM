import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'scripts/openhands-exec'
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
if __name__=='__main__':unittest.main()
