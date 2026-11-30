#!/usr/bin/env python3
"""Benchmark Qwen3-Coder-30B server throughput across context and concurrency.

Starts a llama-server for each (context, concurrency) pair.  Context is per
request: the server context is scaled by concurrent requests so every request
has room for the requested prompt and output.  Results use llama-server's
prompt/decode timings (not HTTP wall time) and report aggregate throughput.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def post(url: str, payload: dict, timeout: int = 7200) -> dict:
    request = urllib.request.Request(url, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def wait_ready(base_url: str, process: subprocess.Popen, log: Path) -> None:
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"llama-server exited {process.returncode}; see {log}")
        try:
            post(f"{base_url}/tokenize", {"content": "ready"}, timeout=10)
            return
        except Exception:
            time.sleep(2)
    raise TimeoutError("llama-server did not become ready")


def make_prompt(base_url: str, target: int) -> tuple[str, int]:
    # Repetition of a simple coding token keeps the test synthetically neutral.
    unit = " code"
    copies = max(1, target)
    for _ in range(18):
        text = unit * copies
        actual = len(post(f"{base_url}/tokenize", {"content": text})["tokens"])
        if abs(actual - target) <= max(2, target // 500):
            return text, actual
        copies = max(1, round(copies * target / max(actual, 1)))
    return text, actual


def completion(base_url: str, prompt: str, output_tokens: int) -> dict:
    result = post(f"{base_url}/completion", {
        "prompt": prompt, "n_predict": output_tokens, "temperature": 0,
        "ignore_eos": True, "cache_prompt": False,
    })
    timing = result.get("timings", {})
    return {
        "prompt_tokens": int(timing.get("prompt_n", 0)),
        "generated_tokens": int(timing.get("predicted_n", 0)),
        "prompt_tps": float(timing.get("prompt_per_second", 0)),
        "decode_tps": float(timing.get("predicted_per_second", 0)),
    }


def aggregate(rows: list[dict], key_tokens: str, key_tps: str) -> float:
    durations = [row[key_tokens] / row[key_tps] for row in rows if row[key_tps] > 0]
    return sum(row[key_tokens] for row in rows) / max(durations) if durations else 0.0


def run_case(args: argparse.Namespace, context: int, clients: int) -> dict:
    server_context = max(2048, (context + args.output_tokens + 64) * clients)
    base_url = f"http://127.0.0.1:{args.port}"
    log = args.output_dir / f"server-c{context}-n{clients}.log"
    command = [args.server, "--model", args.model, "--host", "127.0.0.1", "--port", str(args.port),
               "--ctx-size", str(server_context), "--parallel", str(clients), "--n-gpu-layers", "all",
               "--flash-attn", "on", "--cache-type-k", args.cache_type, "--cache-type-v", args.cache_type,
               "--no-webui"]
    with log.open("wb") as handle:
        process = subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT)
        try:
            wait_ready(base_url, process, log)
            prompt, actual_context = make_prompt(base_url, context)
            # Warm the scheduler with a small request; never cache the test prompt.
            completion(base_url, " warmup", min(8, args.output_tokens))
            with ThreadPoolExecutor(max_workers=clients) as pool:
                rows = list(pool.map(lambda _: completion(base_url, prompt, args.output_tokens), range(clients)))
            return {
                "context_target": context, "context_actual": actual_context, "concurrency": clients,
                "server_context": server_context, "cache_type": args.cache_type,
                "aggregate_prefill_tps": aggregate(rows, "prompt_tokens", "prompt_tps"),
                "aggregate_decode_tps": aggregate(rows, "generated_tokens", "decode_tps"),
                "requests": rows, "status": "ok",
            }
        except Exception as error:
            return {"context_target": context, "concurrency": clients, "server_context": server_context,
                    "cache_type": args.cache_type, "status": "failed", "error": str(error)}
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def plot(rows: list[dict], metric: str, ylabel: str, path: Path) -> None:
    import matplotlib.pyplot as plt
    successful = [row for row in rows if row["status"] == "ok"]
    plt.figure(figsize=(10, 6))
    for clients in (1, 2, 4):
        series = [row for row in successful if row["concurrency"] == clients]
        plt.plot([row["context_target"] for row in series], [row[metric] for row in series], marker="o", label=f"{clients} requests")
    plt.xscale("symlog", linthresh=100)
    plt.xticks([100, 10_000, 50_000, 100_000], ["100", "10k", "50k", "100k"])
    plt.xlabel("Context tokens per request")
    plt.ylabel(ylabel)
    plt.title(f"Qwen3-Coder-30B on Jetson: {ylabel}")
    plt.grid(True, alpha=0.3)
    plt.legend(title="Concurrent requests")
    plt.tight_layout()
    plt.savefig(path, dpi=180)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--output-tokens", type=int, default=128)
    parser.add_argument("--cache-type", default="q4_0")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for context in (100, 10_000, 50_000, 100_000):
        for clients in (1, 2, 4):
            row = run_case(args, context, clients)
            rows.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
            (args.output_dir / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    fields = ["context_target", "context_actual", "concurrency", "server_context", "cache_type", "aggregate_prefill_tps", "aggregate_decode_tps", "status", "error"]
    with (args.output_dir / "results.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    plot(rows, "aggregate_prefill_tps", "Total prefill tokens / second", args.output_dir / "prefill-total-tps.png")
    plot(rows, "aggregate_decode_tps", "Total decode tokens / second", args.output_dir / "decode-total-tps.png")


if __name__ == "__main__":
    main()
