#!/usr/bin/env python3
"""Fault-inject two tool responses, then verify repair through the real backend.

Synthetic responses are clearly labeled; recovery and completion use the live
local model. The forwarding proxy never logs prompts, credentials or responses.
"""
import json
import threading
import time
import urllib.request
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import runpy
ROOT=Path(__file__).resolve().parents[2]
from dotenv import dotenv_values
from openhands.sdk import Agent,Conversation,LLM,Tool
from openhands.tools.terminal import TerminalTool
import sys
sys.path.insert(0,str(ROOT/'services/openhands'))
from openhands_runtime import RepairBudget,atomic_json

def main():
 env=dotenv_values(ROOT/'.env',interpolate=False);out=ROOT/'runtime/phase7'/('recovery-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));out.mkdir(parents=True)
 requests=[]
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_POST(self):
   body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append({'stream':body.get('stream',False)})
   if len(requests)<=2:
    name='unknown_fixture_tool' if len(requests)==1 else 'terminal'
    data={'id':'injected-'+str(len(requests)),'object':'chat.completion','created':int(time.time()),'model':'local-model',
          'choices':[{'index':0,'message':{'role':'assistant','content':None,'tool_calls':[{'id':'invalid-'+str(len(requests)),'type':'function','function':{'name':name,'arguments':'{}'}}]},'finish_reason':'tool_calls'}],
          'usage':{'prompt_tokens':0,'completion_tokens':0,'total_tokens':0}}
    encoded=json.dumps(data).encode();content_type='application/json'
   else:
    request=urllib.request.Request('http://127.0.0.1:'+env.get('LITELLM_PORT','4000')+'/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+env.get('LITELLM_MASTER_KEY','')})
    with urllib.request.urlopen(request,timeout=500) as r:encoded=r.read();content_type=r.headers.get('Content-Type','application/json')
   self.send_response(200);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(encoded)));self.end_headers();self.wfile.write(encoded)
 proxy=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=proxy.serve_forever,daemon=True);thread.start()
 events=[];budget=RepairBudget()
 llm=LLM(model='openai/local-model',base_url=f'http://127.0.0.1:{proxy.server_port}/v1',api_key='fixture',max_input_tokens=32768,max_output_tokens=2048,native_tool_calling=True,num_retries=1)
 conv=Conversation(Agent(llm=llm,tools=[Tool(name=TerminalTool.name)]),workspace=str(out),visualizer=None,max_iteration_per_run=8,callbacks=[events.append,budget]);budget.pause=conv.pause
 try:
  conv.send_message('Use terminal to write result.txt containing 42, read it to verify, then finish. If a tool call is rejected, repair it using the advertised tool schema. The first two responses are deliberate fault injection.')
  conv.run()
  checks={'two_rejected_calls':sum(type(e).__name__=='AgentErrorEvent' for e in events)>=2,
          'real_model_recovery':len(requests)>2 and (out/'result.txt').exists() and (out/'result.txt').read_text().strip()=='42',
          'bounded':len(requests)<=8,'budget_not_exhausted':not budget.exhausted}
  atomic_json(out/'report.json',{'checks':checks,'synthetic_responses':2,'real_requests':max(0,len(requests)-2),'tools':[getattr(e,'tool_name',None) for e in events if type(e).__name__=='ActionEvent'],'stats':conv.conversation_stats.model_dump(mode='json')})
  print(json.dumps({'evidence':str(out/'report.json'),'checks':checks}),flush=True)
 finally:conv.close();proxy.shutdown();proxy.server_close();thread.join()
 return int(not all(checks.values()))
if __name__=='__main__':raise SystemExit(main())
