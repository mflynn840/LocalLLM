#!/usr/bin/env python3
"""Run disposable OpenHands coding evaluations and retain evidence for review."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = ('lru', 'debug', 'vision', 'robotics')


def initialize_fixture_git(workspace):
    """Keep agent Git operations inside the disposable fixture repository."""
    if (workspace / '.git').exists():
        raise ValueError('Expected a newly created fixture without Git metadata')
    commands = [
        ['git', 'init', '-q'],
        ['git', 'add', '.'],
        ['git', '-c', 'user.name=OpenHands Evaluation', '-c', 'user.email=eval@localhost',
         '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'Initial evaluation fixture'],
    ]
    for command in commands:
        result = run(command, cwd=workspace, timeout=30)
        if result['returncode'] != 0:
            raise RuntimeError('Could not initialize fixture Git repository: ' + result['stderr'][-1000:])


def run(command, *, cwd, timeout, input_text=None, env=None):
    started = time.monotonic()
    try:
        p = subprocess.run(command, cwd=cwd, input=input_text, text=True, capture_output=True, timeout=timeout, env=env)
        return {'returncode': p.returncode, 'seconds': round(time.monotonic()-started, 2), 'stdout': p.stdout, 'stderr': p.stderr}
    except subprocess.TimeoutExpired as exc:
        def decode(value):
            return value.decode(errors='replace') if isinstance(value, bytes) else (value or '')
        return {'returncode': None, 'seconds': round(time.monotonic()-started, 2), 'stdout': decode(exc.stdout), 'stderr': decode(exc.stderr), 'timeout': True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case', choices=CASES, action='append', help='Repeat to select cases; defaults to all.')
    p.add_argument('--timeout', type=int, default=3600, help='Maximum seconds per agent run.')
    p.add_argument('--grade-timeout', type=int, default=300)
    p.add_argument('--iterations', type=int, default=80)
    p.add_argument('--context', type=int, help='Agent input context limit; backend must support this value.')
    p.add_argument('--python', default=sys.executable, help='Python with NumPy and OpenCV for independent grading.')
    p.add_argument('--grade-only', type=Path, help='Grade an existing workspace; requires exactly one --case.')
    args = p.parse_args()
    if min(args.timeout, args.grade_timeout, args.iterations) <= 0 or (args.context is not None and args.context <= 0): p.error('limits must be positive')
    if '/' in args.python:
        args.python = str(Path(args.python).resolve())
    if args.grade_only and (not args.case or len(args.case) != 1): p.error('--grade-only requires exactly one --case')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    output = ROOT / 'runtime' / 'code-eval' / stamp
    output.mkdir(parents=True)
    all_passed = True
    for case in args.case or CASES:
        directory = output / case; directory.mkdir()
        workspace = args.grade_only.resolve() if args.grade_only else directory / 'workspace'
        if not args.grade_only:
            workspace.mkdir()
            fixture = HERE / 'fixtures' / case
            if fixture.exists(): shutil.copytree(fixture, workspace, dirs_exist_ok=True)
            (workspace / '.openhands-coding-eval').touch()
            (workspace / 'TASK.md').write_text((HERE / 'tasks' / (case + '.md')).read_text())
            initialize_fixture_git(workspace)
        elif not workspace.is_dir(): p.error('workspace does not exist')
        print(f'{case}: workspace {workspace}', flush=True)
        baseline = None
        if case == 'debug' and not args.grade_only:
            baseline = run([args.python, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=workspace, timeout=args.grade_timeout)
        agent = None
        if not args.grade_only:
            command = ['docker', 'compose', '--env-file', str(ROOT / '.env'), '--profile', 'openhands', 'exec', '-T',
                       '-e', f'EVAL_CODING_REPO={workspace}', '-e', f'EVAL_MAX_ITERATIONS={args.iterations}']
            if args.context: command += ['-e', f'CONTEXT_SIZE={args.context}']
            command += ['openhands', 'timeout', '--kill-after=10s', str(args.timeout), 'python', '-']
            try:
                agent = run(command, cwd=ROOT, timeout=args.timeout + 15, input_text=(HERE / 'agent.py').read_text())
            except OSError as exc:
                agent = {'returncode': None, 'error': str(exc)}
            (directory / 'agent.json').write_text(json.dumps(agent, indent=2))
        env = dict(os.environ); env['PYTHONDONTWRITEBYTECODE'] = '1'
        grading = run([args.python, '-I', str(HERE / 'grade.py'), case, str(workspace)], cwd=workspace, timeout=args.grade_timeout, env=env)
        try: checks = json.loads(grading['stdout'].strip().splitlines()[-1])
        except (ValueError, IndexError): checks = {'grader_error': {'pass': False, 'detail': (grading['stderr'] or grading['stdout'])[-2000:]}}
        suite = run([args.python, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=workspace, timeout=args.grade_timeout) if (workspace / 'tests').is_dir() else None
        if case == 'debug':
            original = HERE / 'fixtures/debug/tests/test_app.py'; actual = workspace / 'tests/test_app.py'
            checks['original_tests_unchanged'] = {'pass': actual.is_file() and hashlib.sha256(actual.read_bytes()).digest() == hashlib.sha256(original.read_bytes()).digest()}
            checks['original_and_added_tests'] = {'pass': bool(suite and suite['returncode'] == 0)}
        result = {'case': case, 'workspace': str(workspace), 'configured_context': args.context,
                  'agent': agent, 'baseline_tests': baseline, 'grader': grading, 'checks': checks, 'submitted_tests': suite,
                  'automated_checks_pass': all(c['pass'] for c in checks.values()),
                  'review_required': True}
        all_passed = all_passed and result['automated_checks_pass'] and (agent is None or agent.get('returncode') == 0)
        (directory / 'result.json').write_text(json.dumps(result, indent=2))
        print(f"{case}: automated checks {'passed' if result['automated_checks_pass'] else 'failed'}; review required. Evidence: {directory / 'result.json'}", flush=True)
    print(f'Results: {output}')
    return 0 if all_passed else 1

if __name__ == '__main__':
    raise SystemExit(main())
