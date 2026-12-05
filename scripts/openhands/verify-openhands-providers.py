#!/usr/bin/env python3
"""Live provider discovery and calls, using existing Canvas installations.

Runs inside the Canvas container; never prints credentials or endpoint auth.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from openhands.sdk.mcp import MCPServer, create_mcp_tools


def settings():
    request=urllib.request.Request('http://127.0.0.1:18000/api/settings',headers={'X-Session-API-Key':os.environ.get('SESSION_API_KEY','')})
    return json.load(urllib.request.urlopen(request,timeout=15))['agent_settings']['mcp_config']


def call(client,name,arguments):
    result=client.call_async_from_sync(client.call_tool,name,arguments,timeout=120)
    return '\n'.join(getattr(c,'text','') for c in result.content)


def main():
    records=settings();report={}
    for name in ('context7','serena','npm-playwright-mcp','local-web-search'):
        started=time.monotonic()
        try:
            spec=MCPServer.model_validate(records[name])
            with create_mcp_tools({name:spec},timeout=120) as client:
                schemas={t.name:t.mcp_tool.input_schema for t in client.tools}
                row={'discovered':list(schemas),'schemas':schemas}
                if name=='context7':
                    text=call(client,'query-docs',{'libraryId':'/python/cpython','version':'3.13.9','language':'Python','query':'Python 3.13 pathlib Path.read_text encoding and newline parameter official API reference'})
                    row.update(result=text[:18000],passed='read_text' in text and 'http' in text)
                elif name=='serena':
                    text=call(client,'initial_instructions',{})
                    row['instructions']=text[:18000]
                    # This Serena release exposes a Python REPL facade. The
                    # exact supported API comes from its advertised schema.
                    row['passed']=bool(text)
                elif name=='npm-playwright-mcp':
                    text=call(client,'browser_navigate',{'url':'http://127.0.0.1:18767/'})
                    row.update(result=text[:6000],passed='Phase 7' in text)
                    if row['passed']:
                        row['evaluation']=call(client,'browser_evaluate',{'function':'() => { document.querySelector("button").click(); return document.querySelector("output").textContent; }'})
                        row['passed']='42' in row['evaluation']
                        call(client,'browser_close',{})
                else:
                    # Use discovered fields rather than assuming a provider tool contract.
                    search=next(t for t in client.tools if 'search' in t.name)
                    props=search.mcp_tool.input_schema['properties']
                    args={('query' if 'query' in props else 'q'):'Python 3.13 pathlib documentation'}
                    if 'max_results' in props:args['max_results']=3
                    text=call(client,search.name,args)
                    row.update(result=text[:12000],passed='http' in text)
                    retrieved=call(client,'fetch_url',{'url':'https://docs.python.org/3.13/library/pathlib.html'})
                    row['retrieval_passed']='Path.read_text' in retrieved or 'pathlib' in retrieved
                    row['retrieval_excerpt']=retrieved[:2000]
                report[name]=row
        except Exception as exc:report[name]={'passed':False,'error_type':type(exc).__name__}
        report[name]['seconds']=round(time.monotonic()-started,3)
    print('PROVIDER_EVIDENCE '+json.dumps(report),flush=True)

if __name__=='__main__':main()
