"""Loopback-only live dashboard for Engineering Agent Benchmark runs."""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import yaml

from .core import ROOT, Store, discover

MAX_LOG_LINES = 250
MAX_EVENT_BYTES = 16_000
RUN_ID = re.compile(r"^[0-9a-f]{32}$")


def _json_file(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _yaml_file(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, yaml.YAMLError):
        return {}


def _events(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(errors="replace").splitlines()[-MAX_LOG_LINES:]
    except OSError:
        return []
    events = []
    for line in lines:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            value = {"raw": line[:MAX_EVENT_BYTES]}
        if isinstance(value, dict):
            events.append(value)
    return events


def _text_tail(directory: Path) -> str:
    logs = sorted(
        (directory / "logs" / "commands").glob("*.log"),
        key=lambda path: path.stat().st_mtime,
    )
    if not logs:
        return ""
    try:
        return logs[-1].read_text(errors="replace")[-MAX_EVENT_BYTES:]
    except OSError:
        return ""


def _codex_chat(directory: Path) -> list[dict[str, str]]:
    logs = sorted(
        (directory / "logs" / "commands").glob("*.log"),
        key=lambda path: path.stat().st_mtime,
    )
    if not logs:
        return []
    try:
        lines = logs[-1].read_text(errors="replace").splitlines()[-MAX_LOG_LINES:]
    except OSError:
        return []
    messages = []
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        item = event.get("item") if isinstance(event, dict) else None
        if not isinstance(item, dict) or event.get("type") != "item.completed":
            continue
        item_type = item.get("type")
        if item_type == "agent_message" and isinstance(item.get("text"), str):
            messages.append({"role": "agent", "content": item["text"]})
        elif item_type == "command_execution":
            command = item.get("command", "")
            output = item.get("aggregated_output", "")
            if isinstance(command, str) or isinstance(output, str):
                messages.append(
                    {
                        "role": "terminal",
                        "content": f"$ {command}\n{output}".strip(),
                    }
                )
    return messages[-100:]


def _loop_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    fingerprints = []
    for event in events:
        arguments = event.get("arguments")
        if not isinstance(arguments, dict):
            continue
        fingerprints.append(json.dumps([event.get("name"), arguments], sort_keys=True, default=str))
    longest = current = 0
    previous = None
    for fingerprint in fingerprints:
        current = current + 1 if fingerprint == previous else 1
        longest = max(longest, current)
        previous = fingerprint
    repeated = sum(count - 1 for count in Counter(fingerprints).values() if count > 1)
    return {
        "tool_events": len(fingerprints),
        "repeated_actions": repeated,
        "longest_repeat_streak": longest,
        "suspected_loop": longest >= 3,
    }


def _resource_tail(path: Path) -> dict[str, Any]:
    try:
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
    except OSError:
        return {}
    return rows[-1] if rows else {}


def _latest_recheck(directory: Path) -> dict[str, Any]:
    candidates = sorted(
        (directory / "evaluation").glob("recheck-*.json"),
        key=lambda path: path.stat().st_mtime,
    )
    return _json_file(candidates[-1]) if candidates else {}


def _run_row(record: dict[str, Any]) -> dict[str, Any]:
    directory = Path(record["directory"])
    summary = _json_file(directory / "metrics/summary.json")
    scores = _json_file(directory / "evaluation/scores.json")
    recheck = _latest_recheck(directory)
    current_scores = recheck or scores
    tools = _events(directory / "logs/tools.jsonl")
    wall = summary.get("agent_wall_seconds")
    tokens = summary.get("generated_tokens")
    token_rate = (
        tokens / wall
        if isinstance(tokens, (int, float)) and isinstance(wall, (int, float)) and wall > 0
        else None
    )
    return {
        **record,
        "state": summary.get("state", record.get("state")),
        "score": current_scores.get("score", summary.get("score", record.get("score"))),
        "acceptance_passed": current_scores.get("acceptance_passed"),
        "verification_coverage": current_scores.get("verification_coverage"),
        "rechecked": bool(recheck),
        "generated_tokens": tokens,
        "tokens_per_second": token_rate,
        "tool_calls": summary.get("tool_calls"),
        "failed_tool_calls": summary.get("failed_tool_calls"),
        "supervisor_reprompts": summary.get("supervisor_reprompts"),
        "failure_category": summary.get("failure_category", record.get("failure_category")),
        "loop": _loop_summary(tools),
    }


def overview(output: Path) -> dict[str, Any]:
    store = Store(output)
    try:
        store.db.row_factory = __import__("sqlite3").Row
        records = [
            dict(row) for row in store.db.execute("SELECT * FROM runs ORDER BY created DESC")
        ]
    finally:
        store.db.close()
    return {"runs": [_run_row(record) for record in records]}


def experiment_overview(output: Path, experiment_id: str) -> dict[str, Any]:
    if not RUN_ID.fullmatch(experiment_id):
        raise ValueError("invalid experiment ID")
    manifest = _json_file(output / "experiments" / experiment_id / "experiment.json")
    if not manifest:
        raise ValueError("unknown experiment")
    run_rows = {row["id"]: row for row in overview(output)["runs"]}
    configured = manifest.get("runs", [])
    rows = []
    for item in configured:
        if not isinstance(item, dict):
            continue
        run_id = item.get("run_id")
        if isinstance(run_id, str) and run_id in run_rows:
            rows.append(run_rows[run_id])
        else:
            rows.append(
                {
                    "id": run_id,
                    "task": item.get("task"),
                    "model": item.get("model"),
                    "state": item.get("state", "PENDING"),
                    "score": None,
                    "acceptance_passed": None,
                    "tokens_per_second": None,
                    "tool_calls": None,
                    "supervisor_reprompts": None,
                    "loop": {},
                }
            )
    return {"id": experiment_id, "config": manifest.get("config", {}), "runs": rows}


def experiment_index(output: Path) -> dict[str, Any]:
    all_runs = overview(output)["runs"]
    by_id = {row["id"]: row for row in all_runs}
    result = []
    for path in sorted((output / "experiments").glob("*/experiment.json"), reverse=True):
        manifest = _json_file(path)
        experiment_id = manifest.get("id")
        if not isinstance(experiment_id, str) or not RUN_ID.fullmatch(experiment_id):
            continue
        runs = manifest.get("runs", [])
        states = Counter(
            by_id.get(item.get("run_id"), item).get("state", "PENDING")
            for item in runs
            if isinstance(item, dict)
        )
        result.append(
            {
                "id": experiment_id,
                "name": manifest.get("config", {}).get("name", experiment_id),
                "tasks": manifest.get("config", {}).get("tasks", []),
                "models": manifest.get("config", {}).get("models", []),
                "states": dict(states),
                "total_runs": len(runs),
            }
        )
    return {"experiments": result}


def settings() -> dict[str, Any]:
    return {
        "tasks": [
            {
                "id": task.id,
                "name": task.name,
                "version": task.version,
                "timeout_seconds": task.timeout_seconds,
                "max_generated_tokens": task.max_generated_tokens,
                "max_tool_calls": task.max_tool_calls,
                "max_inference_requests": task.max_inference_requests,
                "network_policy": task.network_policy,
                "evaluator": task.evaluator,
                "supervisor": task.supervisor.model_dump(),
            }
            for task in discover().values()
        ],
        "supervisors": {
            path.stem: _yaml_file(path)
            for path in sorted((ROOT / "configs/supervisors").glob("*.yaml"))
        },
        "profiles": {
            path.stem: _yaml_file(path)
            for path in sorted((ROOT / "configs/profiles").glob("*.yaml"))
        },
        "experiments": {
            path.stem: _yaml_file(path)
            for path in sorted((ROOT / "configs/experiments").glob("*.yaml"))
        },
    }


def run_detail(output: Path, run_id: str) -> dict[str, Any]:
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("invalid run ID")
    store = Store(output)
    try:
        record = store.get(run_id)
    finally:
        store.db.close()
    directory = Path(record["directory"])
    result = _run_row(record)
    result["summary"] = _json_file(directory / "metrics/summary.json")
    result["resolved_config"] = _yaml_file(directory / "resolved_config.yaml")
    result["evaluation"] = _json_file(directory / "evaluation/scores.json")
    result["latest_recheck"] = _latest_recheck(directory)
    result["artifact_requirements"] = _json_file(
        directory / "evaluation" / "artifact_requirements.json"
    )
    result["inference"] = _json_file(directory / "metrics/inference.json")
    result["resources"] = _resource_tail(directory / "metrics/resources.csv")
    result["agent_events"] = _events(directory / "logs/agent.jsonl")
    result["tool_events"] = _events(directory / "logs/tools.jsonl")
    result["supervisor_events"] = _events(directory / "logs/supervisor.jsonl")
    result["external_command_output"] = _text_tail(directory)
    result["chat"] = _codex_chat(directory)
    return result


PAGE = """<!doctype html><meta charset=utf-8><title>Engineering Bench Dashboard</title>
<style>body{font:14px system-ui;margin:0;background:#101318;color:#e8eaed}header{padding:16px;background:#1c2128;position:sticky;top:0}main{padding:16px}table{border-collapse:collapse;width:100%;background:#161b22}th,td{padding:8px;border:1px solid #30363d;text-align:left}tr{cursor:pointer}tr:hover{background:#242b33}.ok{color:#3fb950}.bad{color:#f85149}.warn{color:#d29922}pre{white-space:pre-wrap;max-height:55vh;overflow:auto;background:#161b22;padding:12px}.grid{display:grid;grid-template-columns:2fr 1fr;gap:16px}.cards{display:flex;gap:12px;flex-wrap:wrap}.card{background:#161b22;padding:10px;border-radius:6px;min-width:120px}</style>
<header><b>Engineering Agent Bench — Live Dashboard</b> <span id=updated></span></header><main><div class=cards id=cards></div><div class=grid><section><h2>Runs</h2><table><thead><tr><th>State</th><th>Task</th><th>Model</th><th>Score</th><th>Acceptance</th><th>Tokens/s</th><th>Tools</th><th>Loop</th><th>Supervisor</th></tr></thead><tbody id=runs></tbody></table></section><section><h2 id=detail-title>Run detail</h2><pre id=detail>Select a run to inspect live agent, terminal, supervisor, and evaluation events.</pre></section></div></main>
<script>let selected;const fmt=x=>x==null?'—':typeof x==='number'?x.toFixed(2):x;function row(r){const loop=r.loop||{};return `<tr onclick="show('${r.id}')"><td>${r.state}</td><td>${r.task}</td><td>${r.model}</td><td>${fmt(r.score)}</td><td class="${r.acceptance_passed?'ok':r.acceptance_passed===false?'bad':''}">${fmt(r.acceptance_passed)}</td><td>${fmt(r.tokens_per_second)}</td><td>${fmt(r.tool_calls)}</td><td class="${loop.suspected_loop?'bad':''}">${loop.longest_repeat_streak||0}/${loop.repeated_actions||0}</td><td>${fmt(r.supervisor_reprompts)}</td></tr>`}async function refresh(){const data=await fetch('/api/overview').then(r=>r.json());const runs=data.runs||[];document.querySelector('#runs').innerHTML=runs.map(row).join('');const active=runs.filter(r=>!['COMPLETED','FAILED','TIMED_OUT','CANCELLED','BLOCKED','EVALUATION_FAILED','TOKEN_BUDGET_EXHAUSTED'].includes(r.state)).length;document.querySelector('#cards').innerHTML=`<div class=card>Runs: ${runs.length}</div><div class=card>Active: ${active}</div><div class=card>Loop alerts: ${runs.filter(r=>r.loop?.suspected_loop).length}</div><div class=card>Accepted: ${runs.filter(r=>r.acceptance_passed).length}</div>`;document.querySelector('#updated').textContent='updated '+new Date().toLocaleTimeString();if(selected)show(selected)}async function show(id){selected=id;const d=await fetch('/api/run?id='+encodeURIComponent(id)).then(r=>r.json());document.querySelector('#detail-title').textContent=`Run ${id.slice(0,8)} — ${d.task}`;document.querySelector('#detail').textContent=JSON.stringify({summary:d.summary,resolved_config:d.resolved_config,evaluation:d.evaluation,inference:d.inference,resources:d.resources,loop:d.loop,external_command_output:d.external_command_output,agent_events:d.agent_events,tool_events:d.tool_events,supervisor_events:d.supervisor_events},null,2)}fetch('/api/settings').then(r=>r.json()).then(x=>{const e=document.querySelector('#settings');if(e)e.textContent=JSON.stringify(x,null,2)});refresh();setInterval(refresh,2000)</script>"""

SETTINGS_PANEL = """<details><summary>Task, supervisor, profile, and experiment settings</summary><pre id=settings>Loading settings…</pre></details><script>fetch('/api/settings').then(r=>r.json()).then(x=>document.querySelector('#settings').textContent=JSON.stringify(x,null,2))</script>"""

INDEX_PAGE = """<!doctype html><meta charset=utf-8><title>Engineering Bench Experiments</title><style>body{font:16px system-ui;margin:0;background:#101318;color:#e8eaed}main{max-width:1000px;margin:auto;padding:24px}.card{display:block;padding:16px;margin:12px 0;background:#161b22;color:#e8eaed;text-decoration:none;border-radius:8px}.muted{color:#aab2bf}</style><main><h1>Engineering Agent Bench</h1><p class=muted>Choose an experiment to see only its runs.</p><div id=experiments>Loading experiments…</div></main><script>fetch('/api/experiments').then(r=>r.json()).then(d=>{const e=document.querySelector('#experiments');e.innerHTML=(d.experiments||[]).map(x=>`<a class=card href="/experiments/${x.id}"><b>${x.name}</b><br><span class=muted>${x.id.slice(0,8)} · ${x.total_runs} runs · tasks: ${(x.tasks||[]).join(', ') || '—'} · states: ${Object.entries(x.states||{}).map(([k,v])=>k+': '+v).join(', ')}</span></a>`).join('')||'<p>No experiments have been created.</p>'})</script>"""

EXPERIMENT_PAGE = """<!doctype html><meta charset=utf-8><title>Experiment Console</title>
<style>body{font:14px system-ui;margin:0;background:#0d1117;color:#e6edf3}header{padding:14px 20px;background:#161b22;position:sticky;top:0;z-index:2}a{color:#58a6ff}.muted{color:#8b949e}main{padding:18px}.tabs{display:flex;gap:7px;overflow:auto;padding:10px 0}.tab{border:1px solid #30363d;background:#161b22;color:#e6edf3;border-radius:6px;padding:8px 11px;cursor:pointer;white-space:nowrap}.tab.active{border-color:#58a6ff;background:#1f6feb}.bad{color:#ff7b72}.ok{color:#3fb950}.cards{display:flex;gap:10px;flex-wrap:wrap}.card{background:#161b22;border-radius:7px;padding:10px;min-width:130px}.panel{background:#161b22;border:1px solid #30363d;border-radius:7px;padding:14px;margin-top:10px}pre{white-space:pre-wrap;overflow:auto;max-height:62vh;background:#0d1117;padding:12px;border-radius:5px}.hidden{display:none}</style>
<header><a href="/">Experiments</a> <b id=title>Experiment</b> <span id=updated class=muted></span></header><main><div id=tasks class=tabs></div><div id=cards class=cards></div><div id=sections class=tabs><button class="tab active" data-section=overview>Overview</button><button class=tab data-section=logs>Agent & Terminal</button><button class=tab data-section=supervisor>Supervisor</button><button class=tab data-section=tests>Tests & Evaluation</button><button class=tab data-section=resources>Resources</button><button class=tab data-section=config>Config</button></div><section class=panel><pre id=content>Select a task tab.</pre></section></main>
<script>const experiment='__EXPERIMENT_ID__';let selected=null,section='overview',experimentData=null,detail=null;const q=s=>document.querySelector(s);const fmt=x=>x==null?'—':typeof x==='number'?x.toFixed(2):x;function renderTasks(){const runs=experimentData.runs||[];q('#title').textContent=experimentData.config?.name||experiment;const holder=q('#tasks');holder.innerHTML=runs.map((r,i)=>`<button class="tab ${r.id===selected?'active':''}" onclick="pick(${i})"><b>${r.task||'pending'}</b><br><span class=${r.state==='COMPLETED'?'ok':r.state==='FAILED'||r.state==='BLOCKED'||r.state==='EVALUATION_FAILED'?'bad':'muted'}>${r.state||'PENDING'} · ${fmt(r.score)}</span></button>`).join('');if(!selected&&runs[0])pick(0)}function render(){const r=detail||{};q('#cards').innerHTML=`<div class=card>State<br><b>${r.state||'PENDING'}</b></div><div class=card>Score<br><b>${fmt(r.score)}</b></div><div class=card>Acceptance<br><b>${fmt(r.acceptance_passed)}</b></div><div class=card>Tokens/s<br><b>${fmt(r.tokens_per_second)}</b></div><div class=card>Tools<br><b>${fmt(r.tool_calls)}</b></div><div class=card>Loop<br><b>${r.loop?.longest_repeat_streak||0} streak</b></div>`;const views={overview:{run:r,summary:r.summary,latest_recheck:r.latest_recheck},logs:{external_command_output:r.external_command_output,agent_events:r.agent_events,tool_events:r.tool_events},supervisor:{mode:r.summary?.supervisor_mode,reprompts:r.summary?.supervisor_reprompts,decision:r.summary?.supervisor_last_decision,events:r.supervisor_events},tests:{evaluation:r.evaluation,latest_recheck:r.latest_recheck,artifact_requirements:r.artifact_requirements},resources:{latest_resources:r.resources,inference:r.inference,monitor_errors:r.summary?.monitor_errors},config:{resolved_config:r.resolved_config,experiment_config:experimentData.config}};q('#content').textContent=JSON.stringify(views[section],null,2);q('#updated').textContent='updated '+new Date().toLocaleTimeString()}async function pick(i){const r=experimentData.runs[i];selected=r.id||null;detail=selected?await fetch('/api/run?id='+encodeURIComponent(selected)).then(x=>x.json()):r;renderTasks();render()}async function refresh(){experimentData=await fetch('/api/experiment?id='+experiment).then(x=>x.json());if(selected){const found=experimentData.runs.find(r=>r.id===selected);if(found)detail=await fetch('/api/run?id='+encodeURIComponent(selected)).then(x=>x.json())}renderTasks();render()}document.querySelectorAll('[data-section]').forEach(b=>b.onclick=()=>{section=b.dataset.section;document.querySelectorAll('[data-section]').forEach(x=>x.classList.toggle('active',x===b));render()});refresh();setInterval(refresh,2000)</script>"""


def serve(output: Path, host: str, port: int) -> None:
    if host not in {"127.0.0.1", "::1", "localhost", "0.0.0.0"}:
        raise ValueError("dashboard host must be loopback or 0.0.0.0")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            try:
                if parsed.path == "/":
                    self._send(HTTPStatus.OK, INDEX_PAGE.encode(), "text/html; charset=utf-8")
                elif parsed.path.startswith("/experiments/"):
                    experiment_id = parsed.path.removeprefix("/experiments/")
                    if "/" in experiment_id or not RUN_ID.fullmatch(experiment_id):
                        raise ValueError("invalid experiment ID")
                    page = EXPERIMENT_PAGE.replace("__EXPERIMENT_ID__", experiment_id)
                    page = page.replace(
                        "external_command_output:d.external_command_output,",
                        "parsed_chat:d.chat,external_command_output:d.external_command_output,",
                    )
                    self._send(HTTPStatus.OK, page.encode(), "text/html; charset=utf-8")
                elif parsed.path == "/api/overview":
                    self._json(overview(output))
                elif parsed.path == "/api/experiments":
                    self._json(experiment_index(output))
                elif parsed.path == "/api/experiment":
                    experiment_id = parse_qs(parsed.query).get("id", [""])[0]
                    self._json(experiment_overview(output, experiment_id))
                elif parsed.path == "/api/settings":
                    self._json(settings())
                elif parsed.path == "/api/run":
                    run_id = parse_qs(parsed.query).get("id", [""])[0]
                    self._json(run_detail(output, run_id))
                else:
                    self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            except (OSError, ValueError) as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

        def _json(self, value: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            self._send(status, json.dumps(value, default=str).encode(), "application/json")

        def _send(self, status: HTTPStatus, content: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Dashboard: http://{host}:{port}/")
    try:
        server.serve_forever()
    finally:
        server.server_close()


def start_background(output: Path, host: str, port: int) -> int:
    output.mkdir(parents=True, exist_ok=True)
    (output / "dashboard.token").unlink(missing_ok=True)
    log = (output / "dashboard.log").open("ab", buffering=0)
    command = [
        sys.executable,
        "-m",
        "engineering_bench.cli",
        "dashboard",
        "--output",
        str(output),
        "--host",
        host,
        "--port",
        str(port),
    ]
    process = subprocess.Popen(
        command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
    )
    (output / "dashboard.pid").write_text(str(process.pid) + "\n")
    return process.pid
