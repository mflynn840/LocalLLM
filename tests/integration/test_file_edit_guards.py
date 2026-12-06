import concurrent.futures
import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from tests.support import load_repo_module

class EditGuardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.editor=load_repo_module('guarded_file_editor','services','file-edit-mcp','server.py')

 def test_two_competing_revision_writes_preserve_one_winner(self):
  e=self.editor
  with tempfile.TemporaryDirectory() as tmp,patch.object(e,'ALLOWED_ROOTS',(Path(tmp),)):
   p=Path(tmp)/'data.txt';p.write_text('original\n');digest=hashlib.sha256(p.read_bytes()).hexdigest();barrier=threading.Barrier(2)
   def write(value):
    barrier.wait();return e.replace_text(str(p),'original',value,digest)
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(write,['left','right']))
   parsed=[]
   for result in results:
    try:parsed.append(json.loads(result))
    except json.JSONDecodeError:parsed.append({'ok':str(result).startswith('Edit succeeded.'),'text':str(result)})
   self.assertEqual(sum(bool(r.get('ok')) for r in parsed),1)
   self.assertIn('stale_hash',[r.get('code') for r in parsed]);self.assertIn(p.read_text(),['left\n','right\n'])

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
