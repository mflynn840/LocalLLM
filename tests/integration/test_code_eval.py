import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tests.support import REPO_ROOT

ROOT = REPO_ROOT
GRADER = ROOT / 'benchmarks/code_eval/grade.py'

class GraderTests(unittest.TestCase):
    def test_fixture_git_isolates_restore_from_dirty_parent_repository(self):
        initialize = runpy.run_path(str(ROOT / 'benchmarks/code_eval/run.py'))['initialize_fixture_git']
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            def git(*args, cwd=parent):
                return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True)
            git('init', '-q')
            original = parent / 'app.py'
            original.write_text('parent baseline\n')
            git('add', '.')
            git('-c', 'user.name=Evaluation', '-c', 'user.email=eval@localhost',
                '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'parent')
            original.write_text('uncommitted user change\n')
            fixture = parent / 'runtime/evaluation'
            fixture.mkdir(parents=True)
            (fixture / 'app.py').write_text('fixture baseline\n')
            initialize(fixture)
            (fixture / 'app.py').write_text('agent change\n')
            git('checkout', 'HEAD', '--', 'app.py', cwd=fixture)
            self.assertEqual((fixture / 'app.py').read_text(), 'fixture baseline\n')
            self.assertEqual(original.read_text(), 'uncommitted user change\n')
            self.assertEqual(Path(git('rev-parse', '--show-toplevel', cwd=fixture).stdout.strip()), fixture)

    def grade(self, case, workspace):
        result = subprocess.run([sys.executable, '-I', str(GRADER), case, str(workspace)], capture_output=True, text=True, check=True)
        return json.loads(result.stdout.splitlines()[-1])

    def test_unfixed_fixture_is_rejected(self):
        checks = self.grade('debug', ROOT / 'benchmarks/code_eval/fixtures/debug')
        self.assertFalse(checks['five_defects']['pass'])

    def test_lru_rejects_implementation_with_incorrect_eviction(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'lru.py').write_text('''class LRUCache:
 def __init__(self, capacity): self.data = {}
 def put(self, k, v): self.data[k] = v
 def get(self, k): return self.data.get(k)
 def delete(self, k): return self.data.pop(k, None) is not None
 def clear(self): self.data.clear()
 def resize(self, capacity): pass
''')
            checks = self.grade('lru', tmp)
            self.assertFalse(checks['basic_and_edges']['pass'])
            self.assertFalse(checks['randomized_reference']['pass'])

    def test_missing_submission_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            checks = self.grade('robotics', tmp)
            self.assertFalse(checks['load']['pass'])

if __name__ == '__main__':
    unittest.main()
