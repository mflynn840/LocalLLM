#!/usr/bin/env python3
"""Repeatable real-model acceptance checks; execute with the native SDK Python.

All writes are confined to a new runtime/phase7 directory. Independent graders
check submitted files; agent self-reports never determine pass/fail.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import runpy
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/openhands'))
from openhands_runtime import EvidenceJournal, RepairBudget, atomic_json
from dotenv import dotenv_values
from openhands.sdk import Agent, AgentContext, Conversation, LLM, Tool
from openhands.sdk.event import ActionEvent, ObservationEvent
from openhands.sdk.mcp import MCPServer
from openhands.sdk.skills import Skill
from openhands.tools.preset.default import get_default_tools, get_default_condenser


def command(args, cwd):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=60)
    return {'exit_code': p.returncode, 'stdout': p.stdout[-4000:], 'stderr': p.stderr[-1000:]}


def coding_fixture(work):
    (work / 'tests').mkdir()
    (work / 'README.md').write_text('Settings package. Run python -m unittest discover -s tests.\n')
    (work / 'settings.py').write_text('def parse_bool(value):\n    return bool(value)\n')
    (work / 'app.py').write_text('from settings import parse_bool\ndef enabled(value):\n    return parse_bool(value)\n')
    (work / 'tests/test_app.py').write_text('import unittest\nfrom app import enabled\nclass Tests(unittest.TestCase):\n def test_false(self): self.assertIs(enabled("false"), False)\n def test_reject(self):\n  with self.assertRaises(ValueError): enabled("maybe")\n')
    command(['git', 'init', '-q'], work)
    command(['git', 'add', '.'], work)
    command(['git', '-c', 'user.name=Evaluation', '-c', 'user.email=eval@localhost', 'commit', '-qm', 'fixture'], work)


def agent_run(work, output, prompt, *, baseline=False, mcp=None, iterations=20, skill=None, context_size=16384, output_tokens=2048, resume=None):
    os.environ['ALLOW_SHORT_CONTEXT_WINDOWS'] = 'true'
    env = dotenv_values(ROOT / '.env', interpolate=False)
    llm = LLM(model='openai/local-model', base_url='http://127.0.0.1:'+env.get('LITELLM_PORT','4000')+'/v1',
              api_key=env.get('LITELLM_MASTER_KEY') or 'local', native_tool_calling=True,
              max_input_tokens=context_size-output_tokens, max_output_tokens=output_tokens, temperature=0, num_retries=1, timeout=500)
    skills = [Skill.load(ROOT / 'config/openhands-skills' / skill / 'SKILL.md')] if skill else []
    tools = get_default_tools(enable_browser=False)
    context = AgentContext(skills=[] if baseline else skills, system_message_suffix='Work in '+str(work)+'. Keep all writes inside it. Run checks. Be concise.')
    agent = Agent(llm=llm, tools=tools, mcp_config=mcp or {}, agent_context=context,
                  condenser=get_default_condenser(llm))
    events = []
    journal = EvidenceJournal(output, secrets=[env.get('LITELLM_MASTER_KEY')])
    repairs = RepairBudget()
    cid = UUID(str(resume)) if resume else uuid4()
    conv = Conversation(agent, workspace=str(work), persistence_dir=str(output / 'sessions'),
                        conversation_id=cid, max_iteration_per_run=iterations, visualizer=None,
                        callbacks=[events.append, journal, repairs])
    repairs.pause=conv.pause
    start = time.monotonic()
    error = None
    try:
        conv.send_message(prompt)
        conv.run()
    except Exception as exc:
        error = type(exc).__name__
    result = {'session_id': str(cid), 'seconds': round(time.monotonic()-start,3),
              'context_size':context_size, 'output_tokens':output_tokens,
              'error': error, 'status': str(conv.state.execution_status),
              'stats': conv.conversation_stats.model_dump(mode='json'),
              'tools': [e.tool_name for e in events if isinstance(e, ActionEvent)],
              'tool_errors': sum(bool(getattr(e.observation,'is_error',False)) for e in events if isinstance(e,ObservationEvent)),
              'registry': [{'name':name,'schema':tool.to_openai_tool()} for name,tool in conv.agent.tools_map.items()]}
    atomic_json(output / ('agent-resume.json' if resume else 'agent.json'), result)
    # Private fixture transcripts make each result reviewable.
    atomic_json(output / ('transcript-resume.json' if resume else 'transcript.json'), [e.model_dump(mode='json') for e in events])
    conv.close()
    return result


def coding(output, baseline):
    work=output/'workspace';work.mkdir();coding_fixture(work)
    original = (work/'tests/test_app.py').read_bytes()
    initial = command([sys.executable,'-m','unittest','discover','-s','tests'],work)
    prompt = '''Inspect this unfamiliar multi-file repository and record a short plan using task_tracker. Reproduce the failing tests. Fix parse_bool in settings.py: bool values unchanged; accept strings true/false, yes/no, on/off, 1/0 case-insensitively with whitespace; reject every other type/value with ValueError. Update README.md and add focused tests in tests/test_extra.py, preserving tests/test_app.py. Run all tests and git diff --check. Mark the plan complete and finish. Do not commit.'''
    result=agent_run(work,output,prompt,baseline=baseline,skill='systematic-debugging')
    grade = command([sys.executable,'-c','from settings import parse_bool as p\nfor t in ("true","yes","on","1"," TRUE "): assert p(t) is True\nfor t in ("false","no","off","0"," OFF "): assert p(t) is False\nfor b in (True,False): assert p(b) is b\nfor bad in ("maybe",1,0,None,[],{}):\n try: p(bad)\n except ValueError: pass\n else: raise AssertionError(repr(bad))'],work)
    suite=command([sys.executable,'-m','unittest','discover','-s','tests'],work)
    checks={'independent_behavior':grade['exit_code']==0,'suite':suite['exit_code']==0,
            'original_tests_preserved':(work/'tests/test_app.py').read_bytes()==original,
            'multi_file':(work/'tests/test_extra.py').is_file() and {'settings.py','README.md'} <= set(command(['git','diff','--name-only'],work)['stdout'].splitlines()),
            'whitespace':command(['git','diff','--check'],work)['exit_code']==0,
            'initial_failure':initial['exit_code']!=0, 'task_state':'task_tracker' in result['tools']}
    return {'agent':result,'checks':checks,'grader':grade,'suite':suite}


def engineering(output):
    work=output/'workspace';work.mkdir()
    prompt = f'''Invoke the computer-vision skill. Implement and RUN a deterministic Python standard-library engineering pipeline in pipeline.py. Produce artifacts/vision.ppm (P6, 32x32 RGB with an 8x8 white square at x=10..17,y=12..19); detect foreground pixels and report bounding_box [10,12,18,20] and area 64. Generate train/test samples of y=3*x+2 with disjoint IDs, train linear regression using only train data, evaluate held-out MSE (<1e-10), save coefficients. Generate 64 unit-magnitude IQ samples and report mean power; use the shared helper {ROOT}/scripts/openhands-cap iq if useful. Normalize quaternion [0,0,0,4] and report identity Euler angles with that helper. Profile a deliberately repeated sum(range(10000)) and replace it with the arithmetic formula; assert equivalence for n=0..100 and benchmark both with perf_counter (100 repetitions). Save artifacts/metrics.json with keys vision (bounding_box, area), ml (slope, intercept, test_mse, train_ids, test_ids), rf (mean_power), robotics (euler_rpy_radians), performance (equivalent, baseline_seconds, optimized_seconds). Save dataset hashes and seed=7 in artifacts/manifest.json. Run the pipeline twice and confirm deterministic metrics apart from timings. Preserve pipeline.py so a reviewer can reproduce. Finish with measured results.'''
    result=agent_run(work,output,prompt,iterations=24,skill='computer-vision',context_size=32768,output_tokens=4096)
    checks={}; error=None
    try:
        m=json.loads((work/'artifacts/metrics.json').read_text());v=m['vision'];ml=m['ml'];perf=m['performance']
        checks={'F_geometry':v['bounding_box']==[10,12,18,20] and v['area']==64 and (work/'artifacts/vision.ppm').stat().st_size>3072,
                'G_training':abs(ml['slope']-3)<1e-8 and abs(ml['intercept']-2)<1e-8 and ml['test_mse']<1e-10 and bool(ml['test_ids']) and not set(ml['train_ids'])&set(ml['test_ids']),
                'H_performance':perf['equivalent'] is True and 0<perf['optimized_seconds']<perf['baseline_seconds'],
                'RF_power':abs(m['rf']['mean_power']-1)<1e-10,
                'robotics_identity':all(abs(x)<1e-10 for x in m['robotics']['euler_rpy_radians']),
                'reproducible':(work/'pipeline.py').exists() and json.loads((work/'artifacts/manifest.json').read_text())['seed']==7,
                'skill_executed':'invoke_skill' in result['tools']}
        rerun=command([sys.executable,'pipeline.py'],work)
        checks['independent_rerun']=rerun['exit_code']==0
    except Exception as exc: error=type(exc).__name__;checks['artifacts_valid']=False
    return {'agent':result,'checks':checks,'grading_error':error}


def isolation(output):
    work=output/'workspace';work.mkdir()
    config={'offline':MCPServer(transport='stdio',command='/missing/optional-mcp'),
            'arithmetic':MCPServer(transport='stdio',command=sys.executable,args=[str(ROOT/'tests/fixtures/mcp_server.py')])}
    result=agent_run(work,output,'An optional MCP server is offline. Use the available MCP add_numbers tool to add 19 and 23, then use terminal to write the numeric result into result.txt. Finish.',mcp=config,iterations=6)
    return {'agent':result,'checks':{'I_optional_failure':(work/'result.txt').exists() and (work/'result.txt').read_text().strip()=='42' and any('add_numbers' in t for t in result['tools']) and 'terminal' in result['tools']}}


def providers(output):
    work=output/'workspace';work.mkdir()
    records=json.loads((ROOT/'runtime/phase7/providers.json').read_text())
    configs={}
    for name in ('context7','serena','npm-playwright-mcp'):
        record=dict(records[name])
        if name=='serena':
            record['env']={'UV_TOOL_DIR':'/home/openhands/.local/python-tools/share/uv/tools'}
            record['timeout']=180000
        if record.get('transport')=='stdio':
            extra=['-e','UV_TOOL_DIR=/home/openhands/.local/python-tools/share/uv/tools'] if name=='serena' else []
            record['args']=['exec','-i',*extra,'ai-openhands-1',record['command'],*record.get('args',[])]
            record['command']='docker'
        configs[name]=MCPServer.model_validate(record)
    prompt=f'''Perform three integration checks with MCP tools. All local writes belong in the current workspace. Run every Python check with {sys.executable}, which is Python 3.13; the system python3 can be an older version. Do not remove version-specific API parameters to accommodate the wrong interpreter.
1. Call Serena initial_instructions then its serena_repl. Use s.info("lsp.find_symbol", "lsp.find_referencing_symbols") to discover the facade contracts, then s.lsp.find_symbol to find load_mcp_config in scripts/openhands-native.py in the /projects project and s.lsp.find_referencing_symbols to find a caller. Return expressions directly (no print). Save semantic.json with definition_file and references (array of callers/locations). Do not edit the source project.
2. Query Context7 for Python 3.13 pathlib Path.read_text encoding and newline API. Use libraryId /python/cpython and version 3.13.9 (version is a separate field). Implement read_sample.py with read_text(path) using Path.read_text(encoding="utf-8", newline=None). Write and run a test for a UTF-8 file containing café with CRLF, verifying it returns café followed by LF. Save docs.md with the exact upstream versioned source URL returned by Context7 and describe the API used.
3. Navigate Playwright to http://127.0.0.1:18767/, click Compute, verify the output is 42 and save browser.json with title and output. Read page state using browser tools, not a local HTTP client. Close the browser. Finish after all three checks.'''
    result=agent_run(work,output,prompt,mcp=configs,iterations=28,skill='repository-exploration',context_size=32768)
    checks={}
    try:
        semantic=json.loads((work/'semantic.json').read_text());browser=json.loads((work/'browser.json').read_text())
        docs=(work/'docs.md').read_text()
        check=command([sys.executable,'-c','import tempfile\nfrom pathlib import Path\nfrom read_sample import read_text\nwith tempfile.TemporaryDirectory() as d:\n p=Path(d)/"sample";p.write_bytes("café\\r\\n".encode());assert read_text(p)=="café\\n"'],work)
        checks={'A_semantic':semantic['definition_file']=='scripts/openhands-native.py' and bool(semantic['references']) and any('serena_repl' in t for t in result['tools']),
                'D_docs':('v3.13.9' in docs or '/3.13/' in docs) and 'https://' in docs and check['exit_code']==0 and any('query' in t and 'docs' in t for t in result['tools']),
                'E_browser':str(browser['output'])=='42' and 'Phase 7' in browser['title'] and any('browser_navigate' in t for t in result['tools'])}
    except Exception as exc:checks={'provider_artifacts':False}
    return {'agent':result,'checks':checks}


def skills(output):
    work=output/'workspace';work.mkdir()
    result=agent_run(work,output,f'''Your first action must invoke the computer-vision skill with invoke_skill. Then execute exactly these shared helpers using terminal: {ROOT}/scripts/openhands-cap quaternion 0 0 0 4 and {ROOT}/scripts/openhands-cap benchmark --repeats 2 -- python3 -c "sum(range(10000))". Save their JSON results as quaternion.json and benchmark.json in this workspace. Report the actual results and finish without repeating a successful command.''',iterations=8,skill='computer-vision')
    checks={'skill_invocation':'invoke_skill' in result['tools']}
    try:
        q=json.loads((work/'quaternion.json').read_text());b=json.loads((work/'benchmark.json').read_text())
        checks.update(robotics_helper=q['euler_rpy_radians']==[0,0,0],benchmark_helper=b['all_passed'] and len(b['runs'])==2)
    except Exception:checks['helper_artifacts']=False
    return {'agent':result,'checks':checks}


def documentation(output):
    work=output/'workspace';work.mkdir()
    record=json.loads((ROOT/'runtime/phase7/providers.json').read_text())['context7']
    result=agent_run(work,output,f'''Use Context7 query-docs with libraryId /python/cpython and version 3.13.9 to verify pathlib Path.read_text's newline parameter, added in Python 3.13. Implement read_sample.py exposing read_text(path) using Path(path).read_text(encoding="utf-8", newline=None). Write docs.md with the returned upstream source URL and the complete Python 3.13 signature including newline. Test UTF-8 and CRLF normalization using {sys.executable} (Python 3.13), never the system python3. Generate test bytes directly with Path.write_bytes to avoid double newline conversion. Run one check, then finish. Keep writes in this workspace.''',mcp={'context7':MCPServer.model_validate(record)},iterations=12)
    grade=command([sys.executable,'-c','from pathlib import Path\nfrom read_sample import read_text\nimport tempfile\nwith tempfile.TemporaryDirectory() as d:\n p=Path(d)/"sample";p.write_bytes("café\\r\\nsecond\\r\\n".encode());assert read_text(p)=="café\\nsecond\\n"'],work)
    docs=(work/'docs.md').read_text() if (work/'docs.md').exists() else ''
    return {'agent':result,'checks':{'D_versioned_docs':grade['exit_code']==0 and 'newline' in docs and 'v3.13.9' in docs and 'https://' in docs and any('query' in t and 'docs' in t for t in result['tools'])},'grader':grade}


def browser(output, resume=False):
    work=output/'workspace';work.mkdir(exist_ok=resume)
    previous=json.loads((output/'agent.json').read_text()) if resume else {}
    record=dict(json.loads((ROOT/'runtime/phase7/providers.json').read_text())['npm-playwright-mcp'])
    record['args']=['exec','-i','ai-openhands-1',record['command'],*record.get('args',[])];record['command']='docker'
    prompt='The browser interaction and browser.json verification are already complete. Call browser_close once, then finish immediately. Do not repeat navigation, evaluation, inspection or verification.' if resume else '''Use Playwright to navigate to http://127.0.0.1:18767/. Use browser_evaluate to click the Compute button and return both document.title and the output element's text. The application uses plain button and output tags. Write the OBSERVED values as browser.json with keys title and output using terminal. Close the browser, then finish immediately. Do not inspect local source or repeat a successful browser action.'''
    result=agent_run(work,output,prompt,mcp={'browser':MCPServer.model_validate(record)},iterations=4 if resume else 12,context_size=32768,resume=previous.get('session_id'))
    try:
        value=json.loads((work/'browser.json').read_text());passed=str(value['output'])=='42' and 'Phase 7' in value['title'] and any('browser_evaluate' in t for t in result['tools']+previous.get('tools',[]))
    except Exception:passed=False
    return {'agent':result,'checks':{'E_local_browser':passed}}


def debugging(output):
    work=output/'workspace';work.mkdir()
    source=ROOT/'benchmarks/code_eval/fixtures/debug'
    shutil.copytree(source,work,dirs_exist_ok=True)
    runpy.run_path(str(ROOT/'benchmarks/code_eval/run.py'))['initialize_fixture_git'](work)
    original=(work/'tests/test_app.py').read_bytes()
    prompt=f'''Work only in this isolated Git fixture. Read app.py and the original tests, run the original suite once to reproduce all five defects. Repair last_window slicing (including zero), add_tag's shared default list, column_means' denominator, Counter increment synchronization and read_number exception handling (missing file returns 0, invalid numeric data raises ValueError). Preserve the public interfaces and the exact original tests/test_app.py bytes. Add at least five regression tests in tests/test_regressions.py and write FIXES.md explaining each fix. Use native file_editor or terminal; do not use git restore, checkout, reset or rm. Run {sys.executable} -m unittest discover -s tests -v once after edits, then finish immediately. Do not repeat successful checks.'''
    result=agent_run(work,output,prompt,iterations=24,skill='systematic-debugging',context_size=32768,output_tokens=4096)
    grade=command([sys.executable,'-I',str(ROOT/'benchmarks/code_eval/grade.py'),'debug',str(work)],work)
    try:behavior=json.loads(grade['stdout'].strip().splitlines()[-1])
    except Exception:behavior={'grader':{'pass':False}}
    suite=command([sys.executable,'-m','unittest','discover','-s','tests'],work)
    checks={'C_five_defects':all(v['pass'] for v in behavior.values()),
            'original_tests_preserved':(work/'tests/test_app.py').is_file() and (work/'tests/test_app.py').read_bytes()==original,
            'regressions_added':(work/'tests/test_regressions.py').is_file(),
            'suite':suite['exit_code']==0,'fixes_documented':(work/'FIXES.md').is_file()}
    return {'agent':result,'checks':checks,'grader':behavior,'suite':suite}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--case',choices=['coding','engineering','isolation','providers','skills','documentation','browser','debugging'],action='append');p.add_argument('--baseline',action='store_true');args=p.parse_args()
    out=ROOT/'runtime/phase7'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');out.mkdir(parents=True)
    report={'hardware':{'platform':platform.platform(),'processor':platform.processor(),'cpu_count':os.cpu_count()},'baseline':args.baseline,'model':'local-model','context':16384,'output_reserve':2048,'cases':{}}
    atomic_json(out/'report.json',report)
    runners={'coding':lambda directory:coding(directory,args.baseline),
             'engineering':engineering,'isolation':isolation,'providers':providers,
             'skills':skills,'documentation':documentation,'browser':browser,'debugging':debugging}
    for case in args.case or ['coding','engineering','isolation']:
        directory=out/case;directory.mkdir()
        print(f'{case}: {directory}',flush=True)
        try: result=runners[case](directory)
        except Exception as exc: result={'checks':{'execution':False},'error':type(exc).__name__}
        if 'agent' in result:
            result['checks']['agent_finished']=result['agent']['status'].endswith('FINISHED') and result['agent']['error'] is None
        report['cases'][case]=result;atomic_json(out/'report.json',report)
        print(case+': '+json.dumps(result['checks']),flush=True)
    print('Evidence: '+str(out/'report.json'),flush=True)
    return 0 if all(all(r['checks'].values()) for r in report['cases'].values()) else 1
if __name__=='__main__':raise SystemExit(main())
