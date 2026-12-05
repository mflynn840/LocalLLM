"""Real SDK lifecycle checks; no inference and no mocked MCP transport."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from tests.support import REPO_ROOT

try:
    from openhands.sdk import Agent, Conversation, LLM
    from openhands.sdk.mcp import MCPServer, create_mcp_tools
    from openhands.sdk.mcp.definition import MCPToolAction
except ImportError:
    Agent=None

FIXTURE=REPO_ROOT/'tests/fixtures/mcp_lifecycle_server.py'

def config():return {'lifecycle':MCPServer(transport='stdio',command=sys.executable,args=[str(FIXTURE)])}

@unittest.skipIf(Agent is None,'Requires native SDK environment')
class MCPLifecycleTests(unittest.TestCase):
    def test_dynamic_discovery_timeout_recovery_and_child_cleanup(self):
        client=create_mcp_tools(config(),timeout=20)
        try:
            result=client.call_async_from_sync(client.call_tool,'process_id',{},timeout=5)
            pid=int(result.content[0].text)
            client.call_async_from_sync(client.call_tool,'expose_tool',{},timeout=5)
            deadline=time.monotonic()+5
            while not any(t.name=='multiplied' for t in client.tools) and time.monotonic()<deadline:time.sleep(.05)
            self.assertIn('multiplied',[t.name for t in client.tools])
            result=client.call_async_from_sync(client.call_tool,'multiplied',{'value':14},timeout=5)
            self.assertIn('42',str(result))
            delay=next(t for t in client.tools if t.name=='delay')
            delay.executor.timeout=.1
            observation=delay.executor(MCPToolAction(data={'seconds':5}))
            self.assertTrue(observation.is_error)
            self.assertIn('timed out',str(observation))
            result=client.call_async_from_sync(client.call_tool,'identity',{'value':6},timeout=5)
            self.assertIn('6',str(result))
        finally:client.sync_close()
        client.sync_close()
        with self.assertRaises(ProcessLookupError):os.kill(pid,0)

    def test_optional_start_failure_and_post_start_crash_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            llm=LLM(model='openai/local-model',api_key='local',max_input_tokens=32768,max_output_tokens=2048)
            servers={**config(),'unavailable':MCPServer(transport='stdio',command='/missing/optional'),
                     'healthy':MCPServer(transport='stdio',command=sys.executable,args=[str(FIXTURE)])}
            conv=Conversation(Agent(llm=llm,tools=[],mcp_config=servers),workspace=tmp,visualizer=None)
            try:
                # execute_tool initializes the same registry used by real agents.
                conv.send_message('Initialize fixture tools without inference.')
                tool=conv.agent.tools_map['lifecycle_identity']
                self.assertIn('healthy_identity',conv.agent.tools_map)
                broken=conv.agent.tools_map['lifecycle_crash']
                obs=conv.execute_tool('lifecycle_crash',MCPToolAction(data={}))
                self.assertTrue(obs.is_error)
                obs=conv.execute_tool('healthy_identity',MCPToolAction(data={'value':42}))
                self.assertIn('42',str(obs))
                # Runtime addition is an SDK operation, with its own server prefix.
                conv.add_mcp_servers({'later':MCPServer(transport='stdio',command=sys.executable,args=[str(FIXTURE)])})
                self.assertIn('later_identity',conv.agent.tools_map)
            finally:conv.close()

if __name__=='__main__':unittest.main()
