import concurrent.futures
import hashlib
import importlib.util
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
try:
 from mcp.server.fastmcp import FastMCP
except ImportError:FastMCP=None

@unittest.skipIf(FastMCP is None,'Run in file-edit-mcp service with its pinned MCP 1.x API')
class EditGuardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  spec=importlib.util.spec_from_file_location('guarded_file_editor',Path(__file__).resolve().parents[1]/'services/file-edit-mcp/server.py')
  cls.editor=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.editor)

 def test_two_competing_revision_writes_preserve_one_winner(self):
  e=self.editor
  with tempfile.TemporaryDirectory() as tmp,patch.object(e,'ALLOWED_ROOTS',(Path(tmp),)):
   p=Path(tmp)/'data.txt';p.write_text('original\n');digest=hashlib.sha256(p.read_bytes()).hexdigest();barrier=threading.Barrier(2)
   def write(value):
    barrier.wait();return json.loads(e.replace_text(str(p),'original',value,digest))
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(write,['left','right']))
   self.assertEqual(sum(r['ok'] for r in results),1)
   self.assertIn('stale_hash',[r.get('code') for r in results]);self.assertIn(p.read_text(),['left\n','right\n'])

 def test_bulk_stale_revision_does_not_modify_other_files(self):
  e=self.editor
  with tempfile.TemporaryDirectory() as tmp,patch.object(e,'ALLOWED_ROOTS',(Path(tmp),)):
   a=Path(tmp)/'a';b=Path(tmp)/'b';a.write_text('old');b.write_text('old');digest=hashlib.sha256(b'old').hexdigest();b.write_text('external edit')
   edits=[e.FileTextEdit(path=str(p),old_text='old',new_text='new',expected_sha256=digest) for p in (a,b)]
   result=json.loads(e.bulk_edit(edits));self.assertFalse(result['ok']);self.assertEqual(a.read_text(),'old');self.assertEqual(b.read_text(),'external edit')

 def test_sensitive_and_symlink_escape_are_rejected(self):
  e=self.editor
  with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory() as outside,patch.object(e,'ALLOWED_ROOTS',(Path(tmp),)):
   root=Path(tmp);(root/'escape').symlink_to(outside,target_is_directory=True)
   for p in (root/'.env',root/'escape/data'):
    with self.assertRaises(ValueError):e.resolve_allowed_path(str(p))

if __name__=='__main__':unittest.main()
