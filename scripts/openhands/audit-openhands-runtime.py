#!/usr/bin/env python3
"""Export native tool contracts and installed dependency provenance without keys."""
import importlib.metadata as metadata
import json
import os
import platform
import tempfile
from pathlib import Path
from openhands.sdk import Agent,AgentContext,Conversation,LLM,Tool
from openhands.sdk.tool.registry import list_registered_tools,is_tool_available,is_tool_usable
from openhands.tools.preset.default import get_default_tools
from openhands.tools.apply_patch import ApplyPatchTool
from openhands.tools.glob import GlobTool
from openhands.tools.grep import GrepTool
ROOT=Path(__file__).resolve().parents[2]


def main():
    tools=get_default_tools(enable_browser=False)+[Tool(name=t.name) for t in (ApplyPatchTool,GlobTool,GrepTool)]
    agent=Agent(llm=LLM(model='openai/local-model',api_key='local',max_input_tokens=32768),tools=tools,agent_context=AgentContext())
    with tempfile.TemporaryDirectory() as tmp:
        conv=Conversation(agent,workspace=tmp,visualizer=None)
        try:
            conv.send_message('Tool audit only; no inference.')
            registry=[{'registered':n,'available':is_tool_available(n),'usable':is_tool_usable(n)} for n in list_registered_tools()]
            exposed={name:tool.to_openai_tool() for name,tool in conv.agent.tools_map.items()}
            system=conv.agent.static_system_message
        finally:conv.close()
    distributions=[]
    for dist in sorted(metadata.distributions(),key=lambda d:d.metadata['Name'].lower()):
        distributions.append({'name':dist.metadata['Name'],'version':dist.version,
            'license':dist.metadata.get('License-Expression') or dist.metadata.get('License') or 'Review package license files',
            'upstream':dist.metadata.get_all('Project-URL') or [dist.metadata.get('Home-page') or 'not declared']})
    result={'python':platform.python_version(),'platform':platform.platform(),'registry':registry,'exposed_tools':exposed,
            'base_system_prompt':system,'dependencies':distributions,'inference':False}
    output=ROOT/'runtime/phase7/runtime-audit.json';output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2,default=str));output.chmod(0o600)
    print(json.dumps({'output':str(output),'registered':len(registry),'exposed':list(exposed),'dependencies':len(distributions)}))
if __name__=='__main__':main()
