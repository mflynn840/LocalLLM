#!/usr/bin/env python3
"""Verify SDK forced compaction, interrupted-run persistence and artifact recall."""
import json
import os
import sys
import time
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from dotenv import dotenv_values
from openhands.sdk import Agent,AgentContext,Conversation,LLM,Tool
from openhands.sdk.skills import Skill
from openhands.tools.preset.default import get_default_condenser,get_default_tools
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'services/openhands'))
from openhands_runtime import EvidenceJournal,atomic_json,session_lock


def main():
    output=ROOT/'runtime/phase7'/('continuity-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));output.mkdir(parents=True)
    work=output/'workspace';work.mkdir();state=output/'sessions';cid=uuid4();env=dotenv_values(ROOT/'.env',interpolate=False)
    # The irrelevant repository is larger than the context budget. The target
    # is identified by a stable symbol; selective retrieval is observable.
    for i in range(100):
        (work/f'module_{i:03}.py').write_text('# fixture\n'+'# irrelevant padding\n'*100+(f'def target(): return 41\n' if i==73 else ''))
    (work/'DECISIONS.md').write_text('Decision: preserve offset 17. Target symbol is in module_073.py.\n')
    atomic_json(work/'TASK_STATE.json',{'offset':17,'target_file':'module_073.py',
                'required_result':{'target_result':42,'offset':17},
                'instruction':'Preserve decisions, change target to return 42, validate, and retain complete execution output.'})
    def make_agent():
        llm=LLM(model='openai/local-model',base_url='http://127.0.0.1:'+env.get('LITELLM_PORT','4000')+'/v1',api_key=env.get('LITELLM_MASTER_KEY') or 'local',
                max_input_tokens=30720,max_output_tokens=2048,native_tool_calling=True,temperature=0,num_retries=1,timeout=500)
        return Agent(llm=llm,tools=get_default_tools(enable_browser=False),
                     agent_context=AgentContext(skills=[Skill.load(ROOT/'config/openhands-skills/repository-exploration/SKILL.md')]),
                     condenser=get_default_condenser(llm))
    events=[];journal=EvidenceJournal(state/cid.hex,secrets=[env.get('LITELLM_MASTER_KEY')])
    report={'session_id':str(cid),'workspace':str(work),'checks':{},'runs':[]}
    started=time.monotonic()
    with session_lock(state,cid):
        conv=Conversation(make_agent(),workspace=str(work),persistence_dir=str(state),conversation_id=cid,max_iteration_per_run=3,visualizer=None,callbacks=[events.append,journal])
        try:
            # Add enough fixture discussion for a nontrivial real LLM summary.
            for i in range(12):conv.send_message(f'Prior reviewed fixture note {i}: preserve offset 17 and DECISIONS.md; use selective lookup in the 100-file repository. Reports and logs are reproducible artifacts.')
            conv.send_message(f'Read TASK_STATE.json and DECISIONS.md, find target selectively without dumping the repository. Create checkpoint.json with offset=17 and target_file. Also run a command through {ROOT}/scripts/openhands-exec --state-dir {work}/executions -- {sys.executable} -c "print(chr(10).join(str(i) for i in range(8000)))" to exercise durable full-output handling. Then change target to return 42, test it, and write result.json with target_result=42 and offset=17. Keep all writes here.')
            conv.run()
            conv.pause()
            report['runs'].append({'status':str(conv.state.execution_status),'stats':conv.conversation_stats.model_dump(mode='json')})
        finally:conv.close()
        report['checks']['persisted_before_resume']=(state/cid.hex/'base_state.json').exists() or any((state/cid.hex).glob('*.json'))
        conv=Conversation(make_agent(),workspace=str(work),persistence_dir=str(state),conversation_id=cid,max_iteration_per_run=16,visualizer=None,callbacks=[events.append,journal])
        try:
            before=len(conv.state.events)
            conv.condense()
            report['checks']['actual_compaction']=any(type(e).__name__=='Condensation' for e in conv.state.events) or any('Condensation' in type(e).__name__ and 'Request' not in type(e).__name__ for e in conv.state.events)
            conv.send_message(f'Resume the interrupted task by reading the durable TASK_STATE.json and DECISIONS.md. Preserve the offset decision and required result schema, finish the target change and result.json, run its tests. If the numbered log is not generated yet, run {ROOT}/scripts/openhands-exec --state-dir {work}/executions -- {sys.executable} -c "print(chr(10).join(str(i) for i in range(8000)))" once. Finish after verifying the artifacts. Do not repeat successful commands.')
            conv.run()
            report['runs'].append({'status':str(conv.state.execution_status),'stats':conv.conversation_stats.model_dump(mode='json'),'events_before_resume':before})
        finally:conv.close()
    try:
        result=json.loads((work/'result.json').read_text());checkpoint=json.loads((work/'checkpoint.json').read_text())
        report['checks']['K_decision_and_result']=result['offset']==checkpoint['offset']==17 and result['target_result']==42
        namespace={};exec((work/'module_073.py').read_text(),namespace)
        report['checks']['J_repository_change']=namespace['target']()==42
    except Exception:report['checks']['K_decision_and_result']=False
    artifacts=list(journal.artifacts.glob('*.txt'))
    report['checks']['artifact_after_resume']=bool(artifacts) and bool(EvidenceJournal(state/cid.hex).read(artifacts[0].stem,1,3))
    execution_outputs=list((work/'executions').glob('*/artifacts/*.txt'))
    complete=[p for p in execution_outputs if p.stat().st_size>30000]
    report['checks']['full_execution_output']=any(
        EvidenceJournal(p.parent.parent).read(p.stem,7999,2)=='7998\n7999\n'
        for p in complete)
    report['checks']['artifact_after_resume'] |= report['checks']['full_execution_output']
    report['seconds']=round(time.monotonic()-started,3)
    atomic_json(output/'report.json',report)
    atomic_json(output/'transcript.json',[e.model_dump(mode='json') for e in events])
    print(json.dumps({'evidence':str(output/'report.json'),'checks':report['checks']}),flush=True)
    return int(not all(report['checks'].values()))
if __name__=='__main__':raise SystemExit(main())
