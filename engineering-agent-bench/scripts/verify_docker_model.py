"""Run the smoke task against a server on an internal Docker network via a loopback relay."""

from __future__ import annotations

import argparse
import json
import subprocess
import uuid
from pathlib import Path

from engineering_bench.core import Model, discover
from engineering_bench.experiments import supervisor_config
from engineering_bench.runner import run

PROXY = """import os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError
class Handler(BaseHTTPRequestHandler):
 def do_POST(self):
  if self.path != "/v1/chat/completions": self.send_error(404); return
  body=self.rfile.read(int(self.headers.get("Content-Length",0)))
  req=Request(os.environ["RELAY_TARGET"]+self.path,data=body,headers={"Content-Type":"application/json"},method="POST")
  try:
   with urlopen(req,timeout=180) as r:
    data=r.read();self.send_response(r.status);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
  except HTTPError as e:
   data=e.read();self.send_response(e.code);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
 def log_message(self,*args): pass
ThreadingHTTPServer(("0.0.0.0",8080),Handler).serve_forever()
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--network", required=True, help="Internal Docker network containing the server"
    )
    parser.add_argument(
        "--target", required=True, help="Unauthenticated server origin, reachable from that network"
    )
    parser.add_argument("--model", required=True, help="Already loaded model identifier")
    parser.add_argument("--output", type=Path, default=Path("runs"))
    parser.add_argument("--wall-seconds", type=int, default=120)
    parser.add_argument("--supervisor", help="Supervisor configuration name or YAML path")
    args = parser.parse_args()
    name = "engbench-relay-" + uuid.uuid4().hex
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                name,
                "--network",
                "bridge",
                "-p",
                "127.0.0.1::8080",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--env",
                f"RELAY_TARGET={args.target}",
                "python:3.12-slim",
                "python",
                "-c",
                PROXY,
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        subprocess.run(
            ["docker", "network", "connect", args.network, name],
            capture_output=True,
            check=True,
            timeout=15,
        )
        result = subprocess.run(
            ["docker", "port", name, "8080/tcp"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        port = int(result.stdout.strip().rsplit(":", 1)[1])
        model = Model(
            id="local_llama_real_check",
            backend="openai",
            model=args.model,
            endpoint=f"http://127.0.0.1:{port}/v1",
            context_window=16384,
            max_tokens=512,
            temperature=0,
            timeout_seconds=45,
        )
        overrides = {
            "timeout_seconds": args.wall_seconds,
            "max_generated_tokens": 4096,
            "max_tool_calls": 30,
        }
        if args.supervisor:
            overrides["supervisor"] = supervisor_config(args.supervisor)
        task = discover()["smoke"].model_copy(update=overrides)
        run_id, state = run(task, model, args.output)
        print(
            json.dumps(
                {
                    "run_id": run_id,
                    "state": state,
                    "summary": str(args.output / run_id / "metrics/summary.json"),
                }
            )
        )
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False, timeout=20)


if __name__ == "__main__":
    main()
