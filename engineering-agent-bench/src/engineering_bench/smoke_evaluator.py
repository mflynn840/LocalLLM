"""Independent smoke checks. Submitted Python runs in a separate container.

The verifier, expected values, and evaluator source are never mounted in the container.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from .docker_backend import remove_container
from .scoring import Criterion, score

WORKER = """import importlib,json,sys
request=json.loads(sys.argv[1])
try:
    value=importlib.import_module("report").calculate(request["prices"],request["rate"])
    print("BENCH_RESULT="+json.dumps({"value":value},allow_nan=False))
except Exception as exc:
    print("BENCH_RESULT="+json.dumps({"error":type(exc).__name__}))
"""


def evaluate(snapshot: Path, image: str, resource_record: Path | None = None) -> dict[str, Any]:
    cases = [([1, 2, 3], 0, 6), ([10, 20], 0.1, 27), ([1, 2], 0.333, 2.0)]
    criteria: list[dict[str, Any]] = []
    for index, (prices, rate, expected) in enumerate(cases):
        name = "engbench-eval-" + uuid.uuid4().hex
        if resource_record is not None:
            temporary = resource_record.with_suffix(".tmp")
            temporary.write_text(json.dumps({"container": name}))
            os.replace(temporary, resource_record)
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            "64",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--mount",
            f"type=bind,src={snapshot.resolve()},dst=/submission,readonly",
            "--workdir",
            "/submission",
            image,
            "python",
            "-c",
            WORKER,
            json.dumps({"prices": prices, "rate": rate}),
        ]
        try:
            # Bound untrusted output on disk and in memory, even if submitted code floods stdout.
            with tempfile.TemporaryFile(mode="w+") as stream:
                result = subprocess.run(
                    ["prlimit", "--fsize=65536", "--core=0", "--", *command],
                    stdout=stream,
                    stderr=stream,
                    text=True,
                    timeout=20,
                    check=False,
                )
                stream.seek(0)
                output = stream.read(65536)
            if result.returncode == 125:
                raise RuntimeError("Docker evaluator could not start")
            lines = [
                line.removeprefix("BENCH_RESULT=")
                for line in output.splitlines()
                if line.startswith("BENCH_RESULT=")
            ]
            answer = json.loads(lines[-1]) if lines and result.returncode == 0 else {}
            passed = answer.get("value") == expected
            reason = None if passed else "incorrect result or execution failure"
        except (subprocess.TimeoutExpired, OSError, ValueError):
            passed, reason = False, "evaluation worker timed out or returned invalid output"
        finally:
            remove_container(name)
            if resource_record is not None:
                resource_record.unlink(missing_ok=True)
        criteria.append(
            {
                "id": f"case_{index}",
                "description": "Calculation regression",
                "max_points": 1,
                "awarded_points": int(passed),
                "status": "pass" if passed else "fail",
                "failure": reason,
            }
        )
    try:
        with (snapshot / "results.json").open("r") as artifact:
            text = artifact.read(1024 * 1024 + 1)
        if len(text) > 1024 * 1024:
            raise ValueError("artifact exceeds evaluation size limit")
        result_json = json.loads(text)
        passed = isinstance(result_json, dict) and result_json.get("total") == 27
    except (OSError, ValueError):
        passed = False
    criteria.append(
        {
            "id": "artifact",
            "description": "JSON results artifact",
            "max_points": 1,
            "awarded_points": int(passed),
            "status": "pass" if passed else "fail",
            "failure": None if passed else "missing or incorrect results.json",
        }
    )
    scored = score(
        [Criterion(**{**criterion, "weight": 1, "gate": True}) for criterion in criteria]
    )
    scored["verification"] = "independent deterministic checks"
    return scored
