import json
import os
import subprocess
import time

import httpx
import pytest

from engineering_bench.core import Model, ProcessManager, State, Store, discover, safe_path
from engineering_bench.experiments import create, leaderboard, resume, rows
from engineering_bench.runner import run


def trusted_smoke():
    return discover()["smoke"].model_copy(update={"execution_backend": "local"})


def test_complete_smoke(tmp_path):
    run_id, state = run(trusted_smoke(), Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    directory = tmp_path / run_id
    assert json.loads((directory / "evaluation/scores.json").read_text())["score"] == 100
    assert (directory / "artifacts/submission/results.json").is_file()
    assert (directory / "metrics/resources.csv").is_file()
    assert "plotly" in (directory / "report.html").read_text().lower()
    store = Store(tmp_path)
    try:
        assert store.get(run_id)["score"] == 100
        states = [
            r[0]
            for r in store.db.execute(
                "SELECT state FROM events WHERE run_id=? ORDER BY rowid", (run_id,)
            )
        ]
        assert states == [
            "PENDING",
            "VALIDATING",
            "PREPARING",
            "RUNNING",
            "COLLECTING_ARTIFACTS",
            "EVALUATING",
            "REPORTING",
            "COMPLETED",
        ]
    finally:
        store.db.close()


def test_each_workspace_is_an_isolated_fresh_starter_copy(tmp_path):
    from engineering_bench.core import hash_tree
    from engineering_bench.runner import prepare_workspace

    task = discover()["multifile_debugging"]
    starter_hash = hash_tree(task.path / "starter")
    first = tmp_path / "first" / "workspace"
    second = tmp_path / "second" / "workspace"
    first.parent.mkdir()
    second.parent.mkdir()

    first_prompt = prepare_workspace(task, first)
    (first / "run-only.txt").write_text("first run's change")
    second_prompt = prepare_workspace(task, second)

    assert not (second / "run-only.txt").exists()
    assert hash_tree(task.path / "starter") == starter_hash
    assert (first / "environment/Dockerfile").is_file()
    assert (second / "environment/README.md").is_file()
    assert "Mandatory project environment setup" in first_prompt
    assert "Mandatory project environment setup" in second_prompt
    assert (first / "CHECKLIST.md").is_file()
    assert (second / "public_tests").is_dir()


def test_budget_exhaustion_preserves_partial_submission(tmp_path):
    task = trusted_smoke().model_copy(update={"max_generated_tokens": 1})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.TOKEN_BUDGET_EXHAUSTED
    directory = tmp_path / run_id
    assert (directory / "artifact_manifest.json").exists()
    assert json.loads((directory / "evaluation/scores.json").read_text())["score"] < 100


def test_inference_failure_preserves_partial_submission(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("engineering_bench.runner.model_request", fail)
    run_id, state = run(
        trusted_smoke(),
        Model(id="remote", backend="openai", endpoint="http://localhost/v1"),
        tmp_path,
    )
    assert state == State.FAILED
    assert (tmp_path / run_id / "artifact_manifest.json").exists()
    assert Store(tmp_path).get(run_id)["failure"].startswith("agent or inference error")


def test_artifact_collection_failure_is_reported_and_run_diagnostics_persist(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("unexcluded symlink in submission")

    monkeypatch.setattr("engineering_bench.runner.FileArtifactStore.collect", fail)
    run_id, state = run(trusted_smoke(), Model(id="fake"), tmp_path)

    directory = tmp_path / run_id
    assert state == State.FAILED
    assert (directory / "metrics/summary.json").is_file()
    assert json.loads((directory / "metrics/summary.json").read_text())["failure_category"] == (
        "artifact_collection"
    )
    assert "unexcluded symlink" in (directory / "logs/artifacts.jsonl").read_text()
    assert json.loads((directory / "evaluation/artifact_requirements.json").read_text()) == {
        "results.json": False
    }
    assert not (directory / "evaluation/scores.json").exists()


def test_artifact_collection_failure_is_retained_when_token_budget_is_exhausted(
    tmp_path, monkeypatch
):
    task = trusted_smoke().model_copy(update={"max_generated_tokens": 1})

    def fail(*args, **kwargs):
        raise ValueError("unexcluded symlink in submission")

    monkeypatch.setattr("engineering_bench.runner.FileArtifactStore.collect", fail)
    run_id, state = run(task, Model(id="fake"), tmp_path)

    assert state == State.TOKEN_BUDGET_EXHAUSTED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["failure_category"] == "artifact_collection"
    assert "artifact collection failed" in summary["failure"]


def test_workspace_cleanup_failure_keeps_collected_artifacts_evaluable(tmp_path, monkeypatch):
    def fail(self):
        raise RuntimeError("Docker resource cleanup failed")

    monkeypatch.setattr("engineering_bench.core.ProcessManager.dispose", fail)
    run_id, state = run(trusted_smoke(), Model(id="fake"), tmp_path)

    directory = tmp_path / run_id
    assert state == State.FAILED
    assert (directory / "artifact_manifest.json").is_file()
    assert (directory / "evaluation/scores.json").is_file()
    summary = json.loads((directory / "metrics/summary.json").read_text())
    assert summary["failure_category"] == "infrastructure"
    assert "workspace cleanup failed" in summary["failure"]
    assert "Docker resource cleanup failed" in (directory / "logs/cleanup.jsonl").read_text()


def test_engineering_tasks_configure_safe_snapshot_exclusions():
    tasks = discover()
    for task_id in (
        "robotics_isaac",
        "parametric_cad",
        "yolo26_hailo",
        "multifile_debugging",
        "factory_game",
    ):
        patterns = tasks[task_id].snapshot_excludes
        assert ".venv/**" in patterns
        assert ".cache/**" in patterns
        assert "**/__pycache__/**" in patterns
    assert "data/**" in tasks["yolo26_hailo"].snapshot_excludes


def test_path_traversal_and_symlink_escape(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "link").symlink_to(tmp_path)
    for candidate in ("../private", "link/private", "/etc/passwd"):
        with pytest.raises(ValueError):
            safe_path(root, candidate)


def test_container_environment_requires_explicit_nonsecret_acceptance(monkeypatch):
    from engineering_bench.core import validate

    task = trusted_smoke().model_copy(update={"container_environment": ["ACCEPT_EULA"]})
    monkeypatch.delenv("ACCEPT_EULA", raising=False)
    assert "required host environment variable is missing: ACCEPT_EULA" in validate(task)
    monkeypatch.setenv("ACCEPT_EULA", "N")
    assert any("must be set to Y" in error for error in validate(task))
    monkeypatch.setenv("ACCEPT_EULA", "Y")
    assert not any("ACCEPT_EULA" in error for error in validate(task))

    credential_task = trusted_smoke().model_copy(
        update={"container_environment": ["OPENAI_API_KEY"]}
    )
    assert any("credentials cannot be forwarded" in error for error in validate(credential_task))


def test_external_setup_can_skip_host_dependency_preflight():
    from engineering_bench.core import validate

    task = trusted_smoke().model_copy(
        update={"execution_backend": "local", "dependencies": ["definitely-not-installed"]}
    )
    assert "dependency unavailable on host: definitely-not-installed" in validate(task)
    assert not any(
        "definitely-not-installed" in error
        for error in validate(task, skip_local_dependencies=True)
    )


def test_process_status_and_cleanup(tmp_path):
    manager = ProcessManager(tmp_path, tmp_path / "logs")
    pid = manager.start("printf hello; sleep 30")
    try:
        for _ in range(100):
            status = manager.status(pid)
            if status["output"]:
                break
            time.sleep(0.01)
        assert status["output"] == "hello"
        assert manager.status(pid, status["next_offset"])["output"] == ""
    finally:
        manager.close()
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_openai_request_and_usage(monkeypatch):
    seen = {}

    def post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, body=json, timeout=timeout)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": "done"}}],
                "usage": {"completion_tokens": 2},
            },
            request=httpx.Request("POST", url),
        )

    from engineering_bench.inference import request

    monkeypatch.setenv("BENCH_TEST_KEY", "secret")
    model = Model(
        id="x", backend="openai", endpoint="http://localhost/v1", api_key_env="BENCH_TEST_KEY",
        temperature=0.4, top_p=0.95, top_k=20, presence_penalty=0.3,
        capabilities=["top_k"],
    )
    assert request(model, [], [], 3, 4, post=post)["usage"]["completion_tokens"] == 2
    assert seen["body"]["max_tokens"] == 4
    assert seen["body"]["temperature"] == 0.4
    assert seen["body"]["top_p"] == 0.95
    assert seen["body"]["top_k"] == 20
    assert seen["body"]["presence_penalty"] == 0.3
    assert 2.9 < seen["timeout"] <= 3
    assert seen["headers"]["Authorization"] == "Bearer secret"


def test_experiment_resume_skips_completed(tmp_path):
    cfg = tmp_path / "experiment.yaml"
    cfg.write_text("name: test\nmodels: [fake]\ntasks: [smoke]\nrepetitions: 1\nbackend: local\n")
    experiment_id = create(cfg, tmp_path)
    first = resume(experiment_id, tmp_path)
    second = resume(experiment_id, tmp_path)
    assert first["runs"][0]["run_id"] == second["runs"][0]["run_id"]
    assert leaderboard(rows(experiment_id, tmp_path))[0]["mean"] == 100


def test_infrastructure_failures_are_excluded_from_leaderboard():
    result = leaderboard(
        [
            {"model": "x", "score": 0, "state": State.FAILED},
            {"model": "x", "score": 80, "state": State.COMPLETED},
        ]
    )
    assert result[0]["mean"] == 80
    assert result[0]["valid_observations"] == 1


def test_http_server_agent_tool_call(tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(payload)
            if len(requests) == 1:
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "read_file", "arguments": '{"path":"prices.py"}'},
                        }
                    ],
                }
            else:
                message = {"role": "assistant", "content": "Done."}
            body = json.dumps(
                {
                    "choices": [{"message": message}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 5},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        model = Model(
            id="mock", backend="openai", endpoint=f"http://127.0.0.1:{server.server_port}/v1"
        )
        run_id, state = run(trusted_smoke(), model, tmp_path)
        assert state == State.COMPLETED
        assert requests[1]["messages"][-1]["role"] == "tool"
        assert "def subtotal" in requests[1]["messages"][-1]["content"]
        assert json.loads((tmp_path / run_id / "evaluation/scores.json").read_text())["score"] < 100
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_file_tools_refuse_symlinks(tmp_path):
    from engineering_bench.workspace_files import read_file, write_file

    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "secret"
    outside.write_text("untouched")
    (root / "link").symlink_to(outside)
    with pytest.raises(OSError):
        read_file(root, "link")
    with pytest.raises(OSError):
        write_file(root, "link", "changed")
    assert outside.read_text() == "untouched"


def test_read_file_rejects_binary_content(tmp_path):
    from engineering_bench.workspace_files import read_file

    root = tmp_path / "workspace"
    root.mkdir()
    (root / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    with pytest.raises(ValueError, match="binary or is not UTF-8 text"):
        read_file(root, "image.png")


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_docker_smoke_and_network_isolation(tmp_path):
    from engineering_bench.core import run_command
    from engineering_bench.docker_backend import DockerProcessManager

    task = discover()["smoke"].model_copy(update={"execution_backend": "docker"})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    assert json.loads((tmp_path / run_id / "evaluation/scores.json").read_text())["score"] == 100
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    manager = DockerProcessManager(workspace, tmp_path / "logs", task.docker_image)
    try:
        command = (
            "python -c 'import socket; socket.create_connection((\"1.1.1.1\", 53), timeout=2)'"
        )
        assert run_command(manager, command, ".", 15)["exit_code"] != 0
        assert run_command(manager, "test ! -e /var/run/docker.sock", ".", 15)["exit_code"] == 0
        assert run_command(manager, "test ! -e /home/michael", ".", 15)["exit_code"] == 0
    finally:
        manager.close()


def test_streaming_tool_calls_and_interrupted_stream():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from engineering_bench.inference import request

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            chunks = [
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_1",
                                        "function": {"name": "read_file", "arguments": '{"path":'},
                                    }
                                ]
                            }
                        }
                    ]
                },
                {
                    "choices": [
                        {"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"x"}'}}]}}
                    ]
                },
                {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 4}},
            ]
            body = "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks)
            if self.path != "/broken/chat/completions":
                body += "data: [DONE]\n\n"
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        result = request(Model(id="x", endpoint=base, stream=True), [], [])
        call = result["choices"][0]["message"]["tool_calls"][0]
        assert json.loads(call["function"]["arguments"]) == {"path": "x"}
        assert result["usage"]["completion_tokens"] == 4
        assert result["_bench_ttft_seconds"] is not None
        with pytest.raises(ValueError, match="interrupted"):
            request(Model(id="x", endpoint=base + "/broken", stream=True), [], [])
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_retry_and_capability_validation():
    from engineering_bench.inference import request

    attempts = []

    def post(url, headers, json, timeout):
        attempts.append(url)
        code = 503 if len(attempts) == 1 else 200
        return httpx.Response(
            code,
            json={"choices": [{"message": {"content": "ok"}}]},
            request=httpx.Request("POST", url),
        )

    model = Model(id="x", endpoint="http://localhost/v1", max_retries=1)
    response = request(model, [], [], post=post)
    assert len(response["_bench_attempts"]) == 2
    assert response["_bench_attempts"][0]["tokens_consumed"] is None
    with pytest.raises(ValueError, match="not declared"):
        request(model.model_copy(update={"top_k": 5}), [], [], post=post)


def test_gpu_energy_and_amd_metrics(tmp_path):
    from engineering_bench.gpu import amd, energy_joules

    device = tmp_path / "card0" / "device"
    device.mkdir(parents=True)
    (device / "vendor").write_text("0x1002")
    (device / "gpu_busy_percent").write_text("25")
    (device / "mem_info_vram_used").write_text(str(1048576))
    readings = amd(tmp_path)
    assert readings[0]["gpu_percent"] == 25
    assert readings[0]["vram_used_mib"] == 1
    assert readings[0]["power_w"] is None
    assert energy_joules([(0, 10), (2, 20)]) == 30
    assert energy_joules([(0, 10)]) is None


def test_context_compaction_preserves_tool_pairs():
    from engineering_bench.context import compact, estimate

    messages = [{"role": "system", "content": "requirements"}, {"role": "user", "content": "task"}]
    for i in range(3):
        messages.extend(
            [
                {"role": "assistant", "tool_calls": [{"id": str(i)}]},
                {"role": "tool", "tool_call_id": str(i), "content": "x" * 100},
            ]
        )
    limit = estimate(messages[:2] + messages[-2:]) + 10
    result, removed = compact(messages, limit)
    assert removed > 0
    assert result[:2] == messages[:2]
    assert result[2:] == messages[-2:]


def test_qwen_context_budgets_use_utf8_bytes_and_include_tool_schemas():
    from engineering_bench.context import compact, estimate
    from engineering_bench.core import Model

    model = Model.model_validate(
        {
            "id": "qwen4_heretic",
            "context_window_tokens": 200000,
            "context_window_bytes": 600000,
            "output_reserve_bytes": 32768,
            "max_tokens": 8192,
        }
    )
    messages = [
        {"role": "system", "content": "code task"},
        {"role": "user", "content": "repair the parser"},
        {"role": "user", "content": "old tool output " + "x" * 600000},
        {"role": "assistant", "content": "inspection"},
        {"role": "user", "content": "continue"},
    ]
    tools = [{"type": "function", "function": {"name": "inspect", "parameters": {"x": "y" * 500}}}]
    prompt_limit = model.context_window_bytes - model.output_reserve_bytes
    assert estimate(messages, tools) > estimate(messages)
    compacted, _ = compact(messages, prompt_limit, tools)
    assert len(compacted) < len(messages)
    assert estimate(compacted, tools) <= prompt_limit
    assert model.context_window_tokens == 200000


def test_context_compaction_uses_exact_counter_instead_of_utf8_bytes():
    from engineering_bench.context import compact

    calls = []

    def exact_count(messages, tools):
        calls.append((len(messages), len(tools or [])))
        return sum(len(item.get("content") or "") for item in messages) + 4 * len(tools or [])

    messages = [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "U"},
        {"role": "assistant", "content": "old"},
        {"role": "tool", "content": "long"},
        {"role": "assistant", "content": "new"},
        {"role": "tool", "content": "x"},
    ]
    tools = [{"type": "function", "function": {"name": "inspect"}}]

    result, removed = compact(messages, 12, tools, counter=exact_count)

    assert result[:2] == messages[:2]
    assert result[2:] == messages[-2:]
    assert removed > 0
    assert calls


def test_exact_qwen_context_configuration_requires_tokenizer_credentials(monkeypatch):
    import yaml

    from engineering_bench.core import ROOT, validate_model

    model = Model.model_validate(
        yaml.safe_load((ROOT / "configs/models/qwen4_heretic.yaml").read_text())
    )
    monkeypatch.setenv("LITELLM_MASTER_KEY", "test-gateway-key")
    monkeypatch.setenv("LLAMA_API_KEY", "test-strata-key")
    assert validate_model(model) == []

    monkeypatch.delenv("LLAMA_API_KEY")
    assert any("tokenizer authentication" in error for error in validate_model(model))


def test_weighted_scoring_partial_credit_and_gate():
    from pydantic import ValidationError

    from engineering_bench.scoring import Criterion, score

    cases = [
        Criterion(
            id="a",
            description="a",
            weight=3,
            max_points=2,
            awarded_points=1,
            status="partial",
            gate=True,
        ),
        Criterion(id="b", description="b", weight=1, max_points=1, awarded_points=1, status="pass"),
    ]
    result = score(cases)
    assert result["score"] == 62.5
    assert result["acceptance_passed"] is False
    assert result["failed_gates"] == ["a"]
    with pytest.raises(ValidationError):
        Criterion(
            id="bad", description="bad", weight=1, max_points=1, awarded_points=2, status="pass"
        )


def test_unverified_criteria_are_not_reported_as_zero_quality():
    from engineering_bench.scoring import Criterion, score

    result = score(
        [
            Criterion(
                id="measured",
                description="Measured behavior",
                weight=2,
                max_points=1,
                awarded_points=1,
                status="pass",
            ),
            Criterion(
                id="hardware",
                description="Physical device",
                weight=1,
                max_points=1,
                awarded_points=0,
                status="unverified",
                gate=True,
            ),
        ]
    )
    assert result["score"] == 100
    assert result["verification_coverage"] == pytest.approx(200 / 3)
    assert result["acceptance_passed"] is False
    assert result["unverified_gates"] == ["hardware"]
    assert result["unverified_criteria"] == ["hardware"]

    only_unverified = score(
        [
            Criterion(
                id="human",
                description="Visual review",
                weight=1,
                max_points=1,
                awarded_points=0,
                status="unverified",
            )
        ]
    )
    assert only_unverified["score"] is None
    assert only_unverified["verification_coverage"] == 0


def test_known_credential_redacted_from_agent_logs(tmp_path, monkeypatch):
    token = 'secret-"\\-value'
    monkeypatch.setenv("BENCH_SECRET_FOR_TEST", token)

    def respond(*args, **kwargs):
        return {
            "choices": [{"message": {"role": "assistant", "content": token}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }

    monkeypatch.setattr("engineering_bench.runner.model_request", respond)
    model = Model(
        id="mock",
        backend="openai",
        endpoint="http://localhost/v1",
        api_key_env="BENCH_SECRET_FOR_TEST",
    )
    run_id, _ = run(trusted_smoke(), model, tmp_path)
    data = (tmp_path / run_id / "logs/agent.jsonl").read_text()
    assert token not in data
    assert "[REDACTED]" in data


def test_scheduler_excludes_overlapping_runs(tmp_path):
    from engineering_bench.scheduler import ExclusiveScheduler

    first = ExclusiveScheduler(tmp_path)
    second = ExclusiveScheduler(tmp_path)
    first.acquire()
    try:
        with pytest.raises(RuntimeError, match="scheduler lock"):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()


def test_lifecycle_rejects_invalid_transition(tmp_path):
    store = Store(tmp_path)
    try:
        store.create("x", "smoke", "fake", tmp_path)
        with pytest.raises(ValueError, match="invalid lifecycle"):
            store.transition("x", State.RUNNING)
        store.transition("x", State.VALIDATING)
        store.transition("x", State.BLOCKED)
        with pytest.raises(ValueError, match="invalid lifecycle"):
            store.transition("x", State.PREPARING)
    finally:
        store.db.close()


def test_command_cancellation_stops_process(tmp_path):
    from threading import Thread

    from engineering_bench.core import run_command

    manager = ProcessManager(tmp_path, tmp_path / "logs")
    marker = tmp_path / "cancel"

    def cancel():
        time.sleep(0.15)
        marker.touch()

    thread = Thread(target=cancel)
    thread.start()
    try:
        result = run_command(manager, "sleep 30", ".", 5, marker)
        assert result["cancelled"] is True
    finally:
        manager.close()
        thread.join()


def test_interrupted_run_recovered_before_next_run(tmp_path):
    store = Store(tmp_path)
    store.create("stale", "smoke", "fake", tmp_path / "stale")
    store.transition("stale", State.VALIDATING)
    store.db.close()
    _, state = run(trusted_smoke(), Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    store = Store(tmp_path)
    try:
        old = store.get("stale")
        assert old["state"] == State.FAILED
        assert "interrupted" in old["failure"]
    finally:
        store.db.close()


def test_experiment_expansion_seed_context_and_profile(tmp_path):
    from engineering_bench.experiments import load

    cfg = tmp_path / "experiment.yaml"
    cfg.write_text(
        "name: matrix\nmodels: [fake]\ntasks: [smoke]\nseeds: [7, 8]\ncontext_lengths: [4096, 8192]\nrepetitions: 2\nbackend: local\nprofile:\n  mode: capability\n  max_tool_calls: 9\n"
    )
    experiment_id = create(cfg, tmp_path)
    items = load(experiment_id, tmp_path)["runs"]
    assert len(items) == 8
    assert {item["seed"] for item in items} == {7, 8}
    assert {item["context_length"] for item in items} == {4096, 8192}


def test_statistics_and_matched_pairs():
    from engineering_bench.statistics import describe, matched_differences

    assert describe([1, 2, 3])["ci95"] is None
    assert describe([2] * 30)["ci95"] == [2, 2]
    rows = [
        {"model": "a", "task": "t", "repetition": 0, "state": "COMPLETED", "score": 80},
        {"model": "b", "task": "t", "repetition": 0, "state": "COMPLETED", "score": 70},
        {"model": "b", "task": "u", "repetition": 0, "state": "FAILED", "score": 0},
    ]
    result = matched_differences(rows, "a", "b")
    assert result["n"] == 1 and result["mean"] == 10


def test_repeated_tool_actions_stop_and_preserve_submission(tmp_path, monkeypatch):
    action = {"name": "read_file", "arguments": {"path": "prices.py"}}
    monkeypatch.setattr("engineering_bench.runner.fake_actions", lambda: [action] * 8)
    run_id, state = run(trusted_smoke(), Model(id="fake"), tmp_path)
    assert state == State.FAILED
    assert (tmp_path / run_id / "artifact_manifest.json").exists()
    store = Store(tmp_path)
    try:
        assert "repeated tool" in store.get(run_id)["failure"]
    finally:
        store.db.close()


def test_task_validation_missing_asset_and_unknown_tool():
    from engineering_bench.core import validate

    task = trusted_smoke().model_copy(
        update={"required_assets": ["../outside"], "permitted_tools": ["unsafe"]}
    )
    errors = validate(task)
    assert any("asset path" in error for error in errors)
    assert any("unknown permitted tool" in error for error in errors)


def test_docker_task_cpu_limit_is_checked_against_daemon(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from engineering_bench.core import Task, validate

    (tmp_path / "PROMPT.md").write_text("task")
    (tmp_path / "REQUIREMENTS.md").write_text("requirements")
    (tmp_path / "starter").mkdir()
    (tmp_path / "public_tests").mkdir()
    task = Task(
        id="cpu-limit",
        version="1",
        name="CPU limit",
        description="validate daemon CPU settings",
        path=tmp_path,
        execution_backend="docker",
        docker_image="local/test:latest",
        cpu_cores=12,
    )

    def fake_run(args, **kwargs):
        if args[:3] == ["docker", "info", "--format"]:
            return SimpleNamespace(returncode=0, stdout="8\n", stderr="")
        if args[:3] == ["docker", "image", "inspect"]:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        raise AssertionError(f"unexpected command: {args}")

    monkeypatch.setattr("engineering_bench.core.subprocess.run", fake_run)
    assert "task cpu_cores (12) exceeds Docker daemon CPUs (8)" in validate(
        task, check_environment=True
    )


def test_report_generation_and_csv(tmp_path):
    from engineering_bench.experiments import make_report

    cfg = tmp_path / "report-experiment.yaml"
    cfg.write_text("name: test\nmodels: [fake]\ntasks: [smoke]\nbackend: local\n")
    experiment_id = create(cfg, tmp_path)
    resume(experiment_id, tmp_path)
    report = make_report(experiment_id, tmp_path)
    assert "Quality versus generated tokens" in report.read_text()
    assert "fake,native,smoke" in report.with_name("leaderboard.csv").read_text()


def test_dataset_mount_cannot_expose_private_or_run_data(tmp_path):
    from engineering_bench.core import ROOT, ReadOnlyMount, validate

    task = trusted_smoke().model_copy(
        update={"read_only_mounts": [ReadOnlyMount(source=ROOT, target="/datasets/root")]}
    )
    assert any("forbidden mount source" in error for error in validate(task))
    task = trusted_smoke().model_copy(
        update={"read_only_mounts": [ReadOnlyMount(source=tmp_path, target="/datasets/output")]}
    )
    _, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.BLOCKED


def test_database_schema_version_survives_reopening(tmp_path):
    first = Store(tmp_path)
    assert first.db.execute("PRAGMA user_version").fetchone()[0] == 2
    first.db.close()
    second = Store(tmp_path)
    try:
        assert second.db.execute("PRAGMA user_version").fetchone()[0] == 2
    finally:
        second.db.close()


def test_experiment_cancellation_and_resume(tmp_path, monkeypatch):
    from threading import Thread

    from engineering_bench.experiments import cancel, load

    cfg = tmp_path / "cancel.yaml"
    cfg.write_text("name: cancel\nmodels: [fake]\ntasks: [smoke]\nbackend: local\n")
    experiment_id = create(cfg, tmp_path)
    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [{"name": "command", "arguments": {"command": "sleep 20"}}],
    )
    worker = Thread(target=resume, args=(experiment_id, tmp_path))
    worker.start()
    try:
        for _ in range(200):
            item = load(experiment_id, tmp_path)["runs"][0]
            if item["state"] == "RUNNING" and item["run_id"]:
                break
            time.sleep(0.01)
        else:
            pytest.fail("run did not start")
        cancel(experiment_id, tmp_path)
        worker.join(timeout=10)
        assert not worker.is_alive()
        assert load(experiment_id, tmp_path)["runs"][0]["state"] == State.CANCELLED
        monkeypatch.undo()
        assert resume(experiment_id, tmp_path)["runs"][0]["state"] == State.COMPLETED
    finally:
        if worker.is_alive():
            cancel(experiment_id, tmp_path)
            worker.join(timeout=10)


def test_external_agent_requires_productivity_and_reports_missing_telemetry(tmp_path):
    from engineering_bench.agents import Agent

    external = Agent(id="external", kind="external", command="printf finished")
    _, state = run(trusted_smoke(), Model(id="fake"), tmp_path, agent=external)
    assert state == State.BLOCKED
    task = trusted_smoke().model_copy(update={"benchmark_mode": "productivity"})
    run_id, state = run(task, Model(id="fake"), tmp_path, agent=external)
    assert state == State.COMPLETED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["agent_harness"] == "external"
    assert summary["generated_tokens"] is None
    assert summary["token_source"] == "unsupported"
    assert summary["tool_calls"] is None
    assert summary["score"] < 100


def test_wall_timeout_preserves_submission(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [{"name": "command", "arguments": {"command": "sleep 10"}}],
    )
    task = trusted_smoke().model_copy(update={"timeout_seconds": 1})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.TIMED_OUT
    assert (tmp_path / run_id / "artifact_manifest.json").exists()
    assert (tmp_path / run_id / "evaluation/scores.json").exists()


def test_evaluator_failure_has_no_quality_score(tmp_path, monkeypatch):
    import subprocess

    original = subprocess.run

    def fail_evaluator(args, *positional, **kwargs):
        if isinstance(args, list) and any(
            str(arg).endswith("/00_smoke_test/evaluate.py") for arg in args
        ):
            raise subprocess.TimeoutExpired(args, 1)
        return original(args, *positional, **kwargs)

    monkeypatch.setattr(subprocess, "run", fail_evaluator)
    run_id, state = run(trusted_smoke(), Model(id="fake"), tmp_path)
    assert state == State.EVALUATION_FAILED
    store = Store(tmp_path)
    try:
        record = store.get(run_id)
        assert record["score"] is None
        assert record["failure_category"] == "evaluator"
    finally:
        store.db.close()


def test_unavailable_hardware_is_blocked(tmp_path):
    task = trusted_smoke().model_copy(update={"required_hardware": ["unsupported-accelerator"]})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.BLOCKED
    store = Store(tmp_path)
    try:
        record = store.get(run_id)
        assert record["score"] is None
        assert record["failure_category"] == "missing_dependency_or_hardware"
    finally:
        store.db.close()


def test_container_cleanup_failure_is_not_silenced(monkeypatch):
    from types import SimpleNamespace

    from engineering_bench.docker_backend import remove_container

    monkeypatch.setattr(
        "engineering_bench.docker_backend.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1),
    )
    with pytest.raises(RuntimeError, match="cannot confirm cleanup"):
        remove_container("example")


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_docker_readonly_dataset_and_process_cleanup(tmp_path):
    import subprocess

    from engineering_bench.core import ReadOnlyMount, run_command
    from engineering_bench.docker_backend import DockerProcessManager

    workspace = tmp_path / "workspace"
    dataset = tmp_path / "dataset"
    workspace.mkdir()
    dataset.mkdir()
    (dataset / "data.txt").write_text("original")
    manager = DockerProcessManager(
        workspace,
        tmp_path / "logs",
        "python:3.12-slim",
        mounts=[ReadOnlyMount(source=dataset, target="/datasets/data")],
    )
    try:
        result = run_command(manager, "echo altered > /datasets/data/data.txt", ".", 15)
        assert result["exit_code"] != 0
        pid = manager.start("sleep 60")
        container = manager.containers[pid]
    finally:
        manager.close()
    assert (dataset / "data.txt").read_text() == "original"
    assert (
        subprocess.run(
            ["docker", "inspect", container], capture_output=True, check=False
        ).returncode
        != 0
    )


def test_model_and_evaluator_plugins_are_selected(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from engineering_bench import evaluation, inference, plugins

    def available_plugins(*, group, name=None):
        if group == "engineering_bench.evaluators" and name == "custom":
            return [SimpleNamespace(name="custom")]
        if group == "engineering_bench.tools":
            return []
        return []

    monkeypatch.setattr("importlib.metadata.entry_points", available_plugins)

    def backend(model, messages, tools, remaining, token_limit):
        return {
            "choices": [{"message": {"role": "assistant", "content": "done"}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1},
            "_bench_usage_source": "server",
        }

    monkeypatch.setattr(inference, "resolve", lambda group, name: backend)
    monkeypatch.setattr(plugins, "resolve", lambda group, name: backend)
    monkeypatch.setattr(
        evaluation,
        "resolve",
        lambda group, name: lambda task, snapshot, directory: {"score": 73, "criteria": []},
    )
    task = trusted_smoke().model_copy(update={"evaluator": "custom"})
    run_id, state = run(task, Model(id="custom", backend="custom"), tmp_path)
    assert state == State.COMPLETED
    assert json.loads((tmp_path / run_id / "evaluation/scores.json").read_text())["score"] == 73


def test_execution_backend_plugin_is_selected(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from engineering_bench import evaluation, execution, plugins

    def available_plugins(*, group, name=None):
        if group == "engineering_bench.evaluators" and name == "custom":
            return [SimpleNamespace(name="custom")]
        if group == "engineering_bench.executors" and name == "plugin":
            return [SimpleNamespace(name="plugin")]
        if group == "engineering_bench.tools":
            return []
        return []

    monkeypatch.setattr("importlib.metadata.entry_points", available_plugins)

    class Backend:
        def validate(self, task):
            return []

        def create(self, task, workspace, logs):
            return ProcessManager(workspace, logs)

    backend = Backend()
    monkeypatch.setattr(plugins, "resolve", lambda group, name: backend)
    monkeypatch.setattr(execution, "resolve", lambda group, name: backend)
    monkeypatch.setattr(
        evaluation, "resolve", lambda group, name: lambda task, snapshot, directory: {"score": 50}
    )
    task = trusted_smoke().model_copy(update={"execution_backend": "plugin", "evaluator": "custom"})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    assert json.loads((tmp_path / run_id / "evaluation/scores.json").read_text())["score"] == 50


def test_monitor_plugin_and_collection_error(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from engineering_bench.monitor import ResourceSampler

    stream_counts = {"started": 0, "stopped": 0}

    class FakeNvidiaStream:
        emitted = False

        def __init__(self, interval):
            self.interval = interval

        def start(self):
            stream_counts["started"] += 1

        def drain(self):
            if self.emitted:
                return []
            self.emitted = True
            return [
                {
                    "timestamp": time.time(),
                    "provider": "nvidia",
                    "available": True,
                    "device_id": "GPU-test",
                }
            ]

        def stop(self):
            stream_counts["stopped"] += 1

    entries = [
        SimpleNamespace(name="custom", load=lambda: lambda: [{"available": True, "device_id": "x"}])
    ]
    monkeypatch.setattr("engineering_bench.monitor.entry_points", lambda **kwargs: entries)
    monkeypatch.setattr("engineering_bench.monitor.NvidiaSmiStream", FakeNvidiaStream)
    sampler = ResourceSampler(tmp_path / "resources.csv", interval=0.01)
    sampler.start()
    time.sleep(0.1)
    sampler.stop()
    records = [
        json.loads(line) for line in (tmp_path / "gpu_resources.jsonl").read_text().splitlines()
    ]
    assert any(record["provider"] == "custom" for record in records)
    assert any(record["device_id"] == "GPU-test" for record in records)
    assert stream_counts == {"started": 1, "stopped": 1}

    class FailedNvidiaStream(FakeNvidiaStream):
        failed = False

        def drain(self):
            if not self.failed:
                self.failed = True
                raise RuntimeError("test collection failure")
            return []

    monkeypatch.setattr("engineering_bench.monitor.NvidiaSmiStream", FailedNvidiaStream)
    sampler = ResourceSampler(tmp_path / "failed.csv", interval=0.01)
    sampler.start()
    sampler.stop()
    assert any("test collection failure" in error for error in sampler.errors)


def test_nvidia_smi_stream_uses_one_looping_process(monkeypatch):
    from io import StringIO

    from engineering_bench.gpu import NvidiaSmiStream

    calls = []

    class FakeProcess:
        stdout = StringIO("GPU-test, 12, 2048, 16303, 42, 80, 2500\n")

        @staticmethod
        def poll():
            return 0

        @staticmethod
        def wait(timeout=None):
            return 0

    def fake_popen(command, **kwargs):
        calls.append((command, kwargs))
        return FakeProcess()

    monkeypatch.setattr("engineering_bench.gpu.shutil.which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr("engineering_bench.gpu.subprocess.Popen", fake_popen)
    stream = NvidiaSmiStream(0.5)
    stream.start()
    time.sleep(0.01)
    readings = stream.drain()
    stream.stop()

    assert len(calls) == 1
    assert calls[0][0][-2:] == ["-lms", "500"]
    assert any(reading.get("device_id") == "GPU-test" for reading in readings)


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_docker_workspace_uses_disk_volume_and_enforces_size_budget(tmp_path):
    from engineering_bench.core import run_command
    from engineering_bench.docker_volume import DockerVolumeManager

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    task = discover()["smoke"].model_copy(update={"max_disk_bytes": 1024 * 1024, "pids_limit": 256})
    manager = DockerVolumeManager(task, workspace, tmp_path / "logs")
    try:
        result = run_command(
            manager,
            'cat /sys/fs/cgroup/pids.max; python -c \'open("large.bin","wb").write(b"x" * 2097152)\'',
            ".",
            15,
        )
        assert result["workspace_disk_budget_exceeded"]
        assert result["output"].splitlines()[0] == "256"
        volume = subprocess.run(
            ["docker", "volume", "inspect", manager.volume],
            capture_output=True,
            text=True,
            check=True,
        )
        options = json.loads(volume.stdout)[0]["Options"] or {}
        assert options.get("type") != "tmpfs"
        snapshot = tmp_path / "snapshot"
        manager.close()
        with pytest.raises(RuntimeError, match="exceeds workspace disk budget"):
            manager.snapshot(snapshot)
    finally:
        manager.dispose()
        import shutil

        shutil.rmtree(tmp_path / "snapshot", ignore_errors=True)
    assert not list(tmp_path.glob(".docker-resources.json"))


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_docker_snapshot_excludes_runtime_data_and_keeps_outputs(tmp_path):
    from engineering_bench.core import run_command
    from engineering_bench.docker_volume import DockerVolumeManager

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    task = discover()["smoke"].model_copy(
        update={
            "snapshot_excludes": [
                ".venv/**",
                "data/**",
                "**/__pycache__/**",
            ]
        }
    )
    manager = DockerVolumeManager(task, workspace, tmp_path / "logs")
    try:
        result = run_command(
            manager,
            "mkdir -p .venv/bin data src/__pycache__ artifacts && "
            "ln -s /usr/bin/python3 .venv/bin/python && "
            "printf model > src/model.py && printf cache > src/__pycache__/model.pyc && "
            "printf dataset > data/image.jpg && printf output > artifacts/result.txt",
            ".",
            15,
        )
        assert result["exit_code"] == 0, result["output"]
        manager.close()
        snapshot = tmp_path / "snapshot"
        manager.snapshot(snapshot)
        assert (snapshot / "src/model.py").read_text() == "model"
        assert (snapshot / "artifacts/result.txt").read_text() == "output"
        assert not (snapshot / ".venv").exists()
        assert not (snapshot / "data").exists()
        assert not (snapshot / "src/__pycache__").exists()
    finally:
        manager.dispose()


def test_command_log_has_size_limit(tmp_path):
    from pathlib import Path

    from engineering_bench.core import run_command

    manager = ProcessManager(tmp_path, tmp_path / "logs")
    manager.max_log_bytes = 1024
    try:
        result = run_command(manager, "python3 -c 'print(\"x\" * 100000)'", ".", 10)
        assert result["output_limit_reached"]
        assert Path(result["log"]).stat().st_size <= 1024
    finally:
        manager.close()


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_docker_recovers_resources_after_harness_crash(tmp_path):
    import subprocess
    import sys

    from engineering_bench.docker_volume import cleanup_orphans

    run_dir = tmp_path / "run"
    workspace = run_dir / "workspace"
    workspace.mkdir(parents=True)
    script = """import os,sys
from pathlib import Path
from engineering_bench.core import discover
from engineering_bench.docker_volume import DockerVolumeManager
run_dir=Path(sys.argv[1])
manager=DockerVolumeManager(discover()["smoke"], run_dir/"workspace", run_dir/"logs")
manager.start("sleep 60")
os._exit(0)
"""
    proc = subprocess.run(
        [sys.executable, "-c", script, str(run_dir)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    record = run_dir / ".docker-resources.json"
    data = json.loads(record.read_text())
    cleanup_orphans(tmp_path)
    assert not record.exists()
    for name in [data["keeper"], *data["containers"]]:
        assert (
            subprocess.run(["docker", "inspect", name], capture_output=True, check=False).returncode
            != 0
        )
    assert (
        subprocess.run(
            ["docker", "volume", "inspect", data["volume"]], capture_output=True, check=False
        ).returncode
        != 0
    )


def test_cleanup_orphans_recovers_legacy_log_directory_records(tmp_path, monkeypatch):
    from engineering_bench import docker_volume

    record = tmp_path / "interrupted-run" / "logs" / ".docker-resources.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}")
    recovered = []
    monkeypatch.setattr(docker_volume, "cleanup_record", recovered.append)
    docker_volume.cleanup_orphans(tmp_path)
    assert recovered == [record]


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_quota_workspace_file_tools_reject_escape(tmp_path):
    from engineering_bench.docker_volume import DockerVolumeManager

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    manager = DockerVolumeManager(discover()["smoke"], workspace, tmp_path / "logs")
    try:
        manager.write_file("nested/file.txt", "value")
        assert manager.read_file("nested/file.txt") == "value"
        with pytest.raises(ValueError):
            manager.read_file("../../etc/passwd")
    finally:
        manager.close()
        manager.dispose()


def test_artifact_manifest_detects_modification(tmp_path):
    from engineering_bench.artifacts import FileArtifactStore

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "file.txt").write_text("before")
    manager = ProcessManager(workspace, tmp_path / "logs")
    store = FileArtifactStore()
    snapshot, manifest = tmp_path / "snapshot", tmp_path / "manifest.json"
    store.collect(manager, snapshot, manifest)
    assert store.verify(snapshot, manifest)
    (snapshot / "file.txt").write_text("after")
    assert not store.verify(snapshot, manifest)


def test_tool_registry_validates_arguments(tmp_path):
    from pydantic import ValidationError

    from engineering_bench.tool_registry import ToolRegistry

    registry = ToolRegistry(["read_file"])
    manager = ProcessManager(tmp_path, tmp_path / "logs")
    with pytest.raises(ValidationError):
        registry.execute({"name": "read_file", "arguments": {"path": 42}}, manager, 5, 5, None)
    with pytest.raises(ValueError):
        registry.execute({"name": "write_file", "arguments": {}}, manager, 5, 5, None)


def test_workspace_path_schema_explains_relative_paths():
    from engineering_bench.tool_registry import ToolRegistry

    definition = next(
        tool
        for tool in ToolRegistry(["read_file"]).definitions()
        if tool["function"]["name"] == "read_file"
    )
    description = definition["function"]["parameters"]["properties"]["path"]["description"]
    assert "workspace-relative" in description.lower()
    assert "not `/workspace/src/game.ts`" in description


def test_command_tool_schema_describes_required_command_argument():
    from engineering_bench.tool_registry import ToolRegistry

    definition = next(
        tool
        for tool in ToolRegistry(["command"]).definitions()
        if tool["function"]["name"] == "run_command"
    )
    parameters = definition["function"]["parameters"]
    assert "command" in parameters["required"]
    assert "non-empty shell command" in parameters["properties"]["command"]["description"]
    assert "fresh container" in parameters["properties"]["command"]["description"]
    tool_description = definition["function"]["description"]
    assert "separate `/tmp`, processes, and localhost" in tool_description
    assert "same command" in tool_description
    assert "timeout" in parameters["properties"]


def test_command_tool_defaults_to_short_timeout_and_allows_explicit_extension(
    tmp_path, monkeypatch
):
    from engineering_bench import tool_registry

    observed = []

    def fake_run_command(manager, command, cwd, timeout, cancel):
        observed.append(timeout)
        return {"exit_code": 0, "output": "ok"}

    monkeypatch.setattr(tool_registry, "run_command", fake_run_command)
    manager = ProcessManager(tmp_path, tmp_path / "logs")
    registry = tool_registry.ToolRegistry(["command"])
    registry.execute(
        {"name": "run_command", "arguments": {"command": "true"}},
        manager,
        remaining=1000,
        max_command_seconds=600,
        cancel=None,
    )
    registry.execute(
        {"name": "run_command", "arguments": {"command": "true", "timeout": 240}},
        manager,
        remaining=1000,
        max_command_seconds=600,
        cancel=None,
    )
    registry.execute(
        {"name": "run_command", "arguments": {"command": "true"}},
        manager,
        remaining=1000,
        max_command_seconds=50,
        cancel=None,
    )
    assert observed == [120, 240, 50]


def test_agent_system_explains_docker_workspace_persistence():
    from engineering_bench.runner import SYSTEM

    assert "fresh isolated container" in SYSTEM
    assert "`/workspace` is the persistent task directory" in SYSTEM
    assert "Avoid revisiting decisions without new evidence" in SYSTEM
    assert "do not emit large code blocks in message text" in SYSTEM


def test_command_tool_public_alias_executes_with_internal_permission(tmp_path):
    from engineering_bench.tool_registry import ToolRegistry

    registry = ToolRegistry(["command"])
    manager = ProcessManager(tmp_path, tmp_path / "logs")
    try:
        assert registry.is_permitted("run_command")
        result = json.loads(
            registry.execute(
                {"name": "run_command", "arguments": {"command": "printf ok"}},
                manager,
                5,
                5,
                None,
            )
        )
        assert result["exit_code"] == 0
        assert result["output"].strip() == "ok"
    finally:
        manager.close()
        manager.dispose()


def test_command_tool_honors_optional_timeout(tmp_path):
    from engineering_bench.tool_registry import ToolRegistry

    manager = ProcessManager(tmp_path, tmp_path / "logs")
    try:
        result = json.loads(
            ToolRegistry(["command"]).execute(
                {
                    "name": "run_command",
                    "arguments": {"command": "sleep 2", "timeout": 1},
                },
                manager,
                10,
                5,
                None,
            )
        )
        assert result["timed_out"]
    finally:
        manager.close()


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_evaluator_bounds_untrusted_output(tmp_path):
    from engineering_bench.smoke_evaluator import evaluate

    (tmp_path / "report.py").write_text(
        'print("x" * 10000000)\ndef calculate(prices, rate): return 1\n'
    )
    result = evaluate(tmp_path, "python:3.12-slim")
    assert result["score"] == 0
    assert result["acceptance_passed"] is False


def test_task_rubric_applies_weights_and_gates(tmp_path, monkeypatch):
    import importlib.metadata

    from engineering_bench import evaluation
    from engineering_bench.core import RubricCriterion

    monkeypatch.setattr(
        evaluation,
        "resolve",
        lambda group, name: (
            lambda task, snapshot, directory: {
                "criteria": [
                    {"id": "a", "status": "partial", "awarded_points": 0.5, "passed": True},
                    {"id": "b", "passed": True},
                ]
            }
        ),
    )
    monkeypatch.setattr(
        importlib.metadata,
        "entry_points",
        lambda **kwargs: (
            [object()]
            if kwargs.get("group") == "engineering_bench.evaluators"
            and kwargs.get("name") == "rubric"
            else []
        ),
    )
    task = trusted_smoke().model_copy(
        update={
            "evaluator": "rubric",
            "scoring_rubric": {
                "a": RubricCriterion(description="A", weight=3, gate=True),
                "b": RubricCriterion(description="B", weight=1),
            },
        }
    )
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    result = json.loads((tmp_path / run_id / "evaluation/scores.json").read_text())
    assert result["score"] == 62.5
    assert not result["acceptance_passed"]


def test_live_command_output_redacts_secrets_across_chunks(tmp_path):
    from pathlib import Path

    manager = ProcessManager(tmp_path, tmp_path / "logs")
    manager.secrets = ["abcdefgh"]
    pid = manager.start(
        'python3 -c \'import sys,time;sys.stdout.write("abc");sys.stdout.flush();time.sleep(.2);sys.stdout.write("defgh");sys.stdout.flush()\''
    )
    try:
        time.sleep(0.1)
        live = manager.status(pid)
        assert "abc" not in live["output"]
        manager.processes[pid][0].wait(timeout=5)
        finished = manager.status(pid)
        assert "abcdefgh" not in finished["output"]
        assert "[REDACTED]" in finished["output"]
        assert "abcdefgh" not in Path(finished["log"]).read_text()
    finally:
        manager.close()


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_evaluator_container_is_recovered_after_crash(tmp_path):
    import subprocess
    import sys

    from engineering_bench.docker_volume import cleanup_orphans

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    snapshot = run_dir / "snapshot"
    snapshot.mkdir()
    (snapshot / "report.py").write_text(
        "import time\ntime.sleep(60)\ndef calculate(prices,rate): return 0\n"
    )
    script = """import sys
from pathlib import Path
from engineering_bench.smoke_evaluator import evaluate
p=Path(sys.argv[1])
evaluate(p/"snapshot", "python:3.12-slim", p/".evaluation-resources.json")
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(run_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    record = run_dir / ".evaluation-resources.json"
    try:
        for _ in range(200):
            if record.exists():
                break
            time.sleep(0.02)
        else:
            pytest.fail("evaluator did not start")
        name = json.loads(record.read_text())["container"]
        for _ in range(200):
            inspect = subprocess.run(["docker", "inspect", name], capture_output=True, check=False)
            if inspect.returncode == 0:
                break
            time.sleep(0.02)
        else:
            pytest.fail("evaluator container was not created")
    finally:
        child.kill()
        child.wait(timeout=5)
    cleanup_orphans(tmp_path)
    assert not record.exists()
    assert (
        subprocess.run(["docker", "inspect", name], capture_output=True, check=False).returncode
        != 0
    )


def test_inference_total_deadline_and_cancellation(tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from engineering_bench.inference import InferenceCancelled, InferenceError, request

    class SlowServer(BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200)
            self.send_header("Content-Length", "10000")
            self.end_headers()
            try:
                for _ in range(100):
                    self.wfile.write(b" ")
                    self.wfile.flush()
                    time.sleep(0.03)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowServer)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        model = Model(
            id="slow",
            backend="openai",
            endpoint=f"http://127.0.0.1:{server.server_port}/v1",
            timeout_seconds=0.3,
        )
        start = time.monotonic()
        with pytest.raises(InferenceError):
            request(model, [], [])
        assert time.monotonic() - start < 1.5
        marker = tmp_path / "cancel"
        cancel_thread = Thread(target=lambda: (time.sleep(0.2), marker.touch()))
        cancel_thread.start()
        try:
            with pytest.raises(InferenceCancelled):
                request(model.model_copy(update={"timeout_seconds": 5}), [], [], cancel=marker)
        finally:
            cancel_thread.join()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_usage_schema_rejects_invalid_token_counts():
    from pydantic import ValidationError

    from engineering_bench.metrics import InferenceUsage

    assert (
        InferenceUsage.model_validate(
            {"prompt_tokens": 2, "completion_tokens": 3}
        ).completion_tokens
        == 3
    )
    for value in (-1, 1.5, True, "3"):
        with pytest.raises(ValidationError):
            InferenceUsage.model_validate({"prompt_tokens": 2, "completion_tokens": value})


def test_concurrent_experiment_requires_explicit_sharing(tmp_path):
    from pydantic import ValidationError

    cfg = tmp_path / "unsafe.yaml"
    cfg.write_text("name: parallel\nmodels: [fake]\ntasks: [smoke]\nmax_concurrent_runs: 2\n")
    with pytest.raises(ValidationError, match="allow_shared_hardware"):
        create(cfg, tmp_path)


@pytest.mark.parametrize("exclusive_device", [False, True])
def test_concurrent_batch_respects_device_locks(tmp_path, monkeypatch, exclusive_device):
    from engineering_bench import experiments

    base = trusted_smoke()
    if exclusive_device:
        base = base.model_copy(update={"gpu_devices": ["GPU-aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"]})
    monkeypatch.setattr(experiments, "discover", lambda: {"smoke": base})
    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [{"name": "command", "arguments": {"command": "sleep .7"}}],
    )
    cfg = tmp_path / "parallel.yaml"
    cfg.write_text(
        "name: parallel\nmodels: [fake]\ntasks: [smoke]\nrepetitions: 2\nbackend: local\nmax_concurrent_runs: 2\nallow_shared_hardware: true\n"
    )
    experiment_id = create(cfg, tmp_path)
    data = resume(experiment_id, tmp_path)
    intervals = []
    for item in data["runs"]:
        assert item["state"] == State.COMPLETED
        events = [
            json.loads(line)
            for line in (tmp_path / item["run_id"] / "logs/lifecycle.jsonl")
            .read_text()
            .splitlines()
        ]
        times = {event["state"]: event.get("monotonic", event["time"]) for event in events}
        intervals.append((times["RUNNING"], times["COLLECTING_ARTIFACTS"]))
    overlap = max(start for start, _ in intervals) < min(end for _, end in intervals)
    assert overlap is (not exclusive_device)


def test_truncated_model_response_does_not_end_run(tmp_path, monkeypatch):
    replies = [
        {
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {"role": "assistant", "content": "I will fix this"},
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
        {
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "one",
                                "function": {
                                    "name": "read_file",
                                    "arguments": '{"path":"prices.py"}',
                                },
                            }
                        ],
                    },
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 5},
        },
        {
            "choices": [
                {"finish_reason": "stop", "message": {"role": "assistant", "content": "Finished"}}
            ],
            "usage": {"prompt_tokens": 30, "completion_tokens": 5},
        },
    ]
    seen = []

    def respond(model, messages, *args):
        seen.append(list(messages))
        return replies.pop(0)

    monkeypatch.setattr("engineering_bench.runner.model_request", respond)
    run_id, state = run(
        trusted_smoke(),
        Model(id="remote", backend="openai", endpoint="http://localhost/v1"),
        tmp_path,
    )
    assert state == State.COMPLETED
    assert len(seen) == 3
    assert "truncated" in seen[1][-1]["content"]
    assert "read_file" in (tmp_path / run_id / "logs/tools.jsonl").read_text()


def test_checklist_supervisor_reprompts_until_checked(tmp_path, monkeypatch):
    from engineering_bench.supervisor_config import SupervisorConfig

    actions = [
        {"name": "__final__", "content": "I am done."},
        {
            "name": "write_file",
            "arguments": {
                "path": "CHECKLIST.md",
                "content": "- [x] Reviewed public requirements\n",
            },
        },
        {"name": "__final__", "content": "Done again."},
    ]
    monkeypatch.setattr("engineering_bench.runner.fake_actions", lambda: actions)
    config = SupervisorConfig(mode="checklist", checklist_path="CHECKLIST.md", max_reprompts=2)
    task = trusted_smoke().model_copy(update={"supervisor": config})
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.COMPLETED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["supervisor_reviews"] == 2
    assert summary["supervisor_reprompts"] == 1
    assert summary["supervisor_last_decision"] == "finish"
    assert summary["score"] < 100  # Checked boxes are not independent evidence.
    events = (tmp_path / run_id / "logs/supervisor.jsonl").read_text()
    assert "Unchecked public checklist" in events


def test_manual_supervisor_reprompts_and_finishes(tmp_path, monkeypatch):
    from threading import Thread

    from engineering_bench.supervisor import submit_manual
    from engineering_bench.supervisor_config import SupervisorConfig

    actions = [
        {"name": "__final__", "content": "first"},
        {"name": "__final__", "content": "second"},
    ]
    monkeypatch.setattr("engineering_bench.runner.fake_actions", lambda: actions)
    task = trusted_smoke().model_copy(
        update={
            "supervisor": SupervisorConfig(mode="manual", max_reprompts=2, manual_wait_seconds=5)
        }
    )
    ids, results = [], []
    worker = Thread(
        target=lambda: results.append(run(task, Model(id="fake"), tmp_path, on_created=ids.append))
    )
    worker.start()
    try:
        for _ in range(300):
            if ids and (tmp_path / ids[0] / "supervisor/request.json").exists():
                break
            time.sleep(0.01)
        else:
            pytest.fail("manual review was not requested")
        folder = tmp_path / ids[0]
        first_request = json.loads((folder / "supervisor/request.json").read_text())
        first = first_request["request_id"]
        assert "task_prompt" in first_request
        assert "recent_tools" in first_request
        submit_manual(folder, "Continue by repairing report.py.", False)
        for _ in range(300):
            request_path = folder / "supervisor/request.json"
            try:
                request_id = json.loads(request_path.read_text())["request_id"]
                if request_id != first:
                    break
            except (OSError, ValueError):
                pass
            time.sleep(0.01)
        else:
            pytest.fail("second manual review was not requested")
        submit_manual(folder, None, True)
        worker.join(timeout=10)
        assert not worker.is_alive()
        assert results[0][1] == State.COMPLETED
        summary = json.loads((folder / "metrics/summary.json").read_text())
        assert summary["supervisor_reprompts"] == 1
        assert summary["supervisor_reviews"] == 2
        assert "Continue by repairing report.py." in (folder / "logs/agent.jsonl").read_text()
    finally:
        if worker.is_alive() and ids:
            (tmp_path / ids[0] / "cancel.request").touch()
            worker.join(timeout=10)


def test_model_supervisor_uses_public_evidence_and_separate_usage(tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from engineering_bench.supervisor_config import SupervisorConfig

    reviews = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            reviews.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            decision = (
                {
                    "action": "continue",
                    "instruction": "Repair the remaining files.",
                    "reason": "Incomplete",
                }
                if len(reviews) == 1
                else {"action": "finish", "instruction": "", "reason": "Review finished"}
            )
            body = json.dumps(
                {
                    "choices": [
                        {
                            "message": {"role": "assistant", "content": json.dumps(decision)},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 4},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        reviewer = Model(
            id="frontier", backend="openai", endpoint=f"http://127.0.0.1:{server.server_port}/v1"
        )
        monkeypatch.setattr("engineering_bench.runner.review_model", lambda config: reviewer)
        monkeypatch.setattr(
            "engineering_bench.runner.fake_actions",
            lambda: [
                {"name": "__final__", "content": "first"},
                {"name": "__final__", "content": "second"},
            ],
        )
        config = SupervisorConfig(mode="model", review_model="frontier", max_reprompts=2)
        run_id, state = run(
            trusted_smoke().model_copy(update={"supervisor": config}), Model(id="fake"), tmp_path
        )
        assert state == State.COMPLETED
        summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
        assert summary["supervisor_input_tokens"] == 20
        assert summary["supervisor_generated_tokens"] == 8
        assert summary["supervisor_reprompts"] == 1
        assert "Private evaluator answer key" not in json.dumps(reviews)
        assert "Repair the remaining files." in (tmp_path / run_id / "logs/agent.jsonl").read_text()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_external_agent_can_resume_with_supervisor_feedback(tmp_path):
    from engineering_bench.agents import Agent
    from engineering_bench.supervisor_config import SupervisorConfig

    agent = Agent(
        id="external",
        kind="external",
        command="printf first",
        resume_command='test -f "$BENCH_SUPERVISOR_FEEDBACK" && printf "%s\\n" "- [x] Done" > CHECKLIST.md && printf resumed',
    )
    config = SupervisorConfig(mode="checklist", checklist_path="CHECKLIST.md", max_reprompts=2)
    task = trusted_smoke().model_copy(
        update={"benchmark_mode": "productivity", "supervisor": config}
    )
    run_id, state = run(task, Model(id="fake"), tmp_path, agent=agent)
    assert state == State.COMPLETED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["supervisor_reprompts"] == 1
    assert summary["supervisor_last_decision"] == "finish"
    assert (tmp_path / run_id / "artifacts/submission/SUPERVISOR_FEEDBACK.md").exists()


def test_supervisor_reprompt_cap_preserves_partial_work(tmp_path, monkeypatch):
    from engineering_bench.supervisor_config import SupervisorConfig

    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [
            {"name": "__final__", "content": "first"},
            {"name": "__final__", "content": "second"},
        ],
    )
    config = SupervisorConfig(mode="checklist", checklist_path="CHECKLIST.md", max_reprompts=1)
    run_id, state = run(
        trusted_smoke().model_copy(update={"supervisor": config}), Model(id="fake"), tmp_path
    )
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert state == State.COMPLETED
    assert summary["supervisor_reprompts"] == 1
    assert summary["supervisor_last_decision"] == "reprompt_limit_reached"
    assert summary["score"] < 100


def test_supervisor_failure_is_recorded_without_discarding_artifacts(tmp_path, monkeypatch):
    from engineering_bench.supervisor_config import SupervisorConfig

    monkeypatch.setattr(
        "engineering_bench.runner.review_model",
        lambda config: Model(id="review", backend="openai", endpoint="http://localhost/v1"),
    )

    def fail(*args, **kwargs):
        raise RuntimeError("review service unavailable")

    monkeypatch.setattr("engineering_bench.supervisor.request", fail)
    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions", lambda: [{"name": "__final__", "content": "done"}]
    )
    task = trusted_smoke().model_copy(
        update={"supervisor": SupervisorConfig(mode="model", review_model="review")}
    )
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.FAILED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["failure_category"] == "supervisor"
    assert summary["supervisor_token_counts_complete"] is False
    assert summary["supervisor_input_tokens"] is None
    assert summary["supervisor_generated_tokens"] is None
    assert summary["supervisor_token_source"] is None
    assert (tmp_path / run_id / "artifact_manifest.json").exists()
    assert (tmp_path / run_id / "evaluation/scores.json").exists()


@pytest.mark.skipif(
    not os.getenv("ENGBENCH_DOCKER_TESTS"), reason="requires Docker and python:3.12-slim"
)
def test_external_agent_supervision_inside_docker(tmp_path):
    from engineering_bench.agents import Agent
    from engineering_bench.supervisor_config import SupervisorConfig

    agent = Agent(
        id="external",
        kind="external",
        command="printf first",
        resume_command='test -f "$BENCH_SUPERVISOR_FEEDBACK" && printf "%s\\n" "- [x] Done" > CHECKLIST.md',
    )
    task = discover()["smoke"].model_copy(
        update={
            "benchmark_mode": "productivity",
            "supervisor": SupervisorConfig(mode="checklist", checklist_path="CHECKLIST.md"),
        }
    )
    run_id, state = run(task, Model(id="fake"), tmp_path, agent=agent)
    assert state == State.COMPLETED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["supervisor_reprompts"] == 1
    assert summary["supervisor_last_decision"] == "finish"


def test_manual_review_cli_accepts_finish(tmp_path, monkeypatch):
    from threading import Thread

    from typer.testing import CliRunner

    from engineering_bench.cli import app
    from engineering_bench.supervisor_config import SupervisorConfig

    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [{"name": "__final__", "content": "Please review."}],
    )
    task = trusted_smoke().model_copy(
        update={"supervisor": SupervisorConfig(mode="manual", manual_wait_seconds=5)}
    )
    ids, results = [], []
    worker = Thread(
        target=lambda: results.append(run(task, Model(id="fake"), tmp_path, on_created=ids.append))
    )
    worker.start()
    try:
        for _ in range(300):
            if ids and (tmp_path / ids[0] / "supervisor/request.json").exists():
                break
            time.sleep(0.01)
        else:
            pytest.fail("manual request not created")
        cli = CliRunner()
        shown = cli.invoke(app, ["run", "review", ids[0], "--output", str(tmp_path)])
        assert shown.exit_code == 0 and "Please review." in shown.stdout
        response = cli.invoke(
            app, ["run", "supervise", ids[0], "--finish", "--output", str(tmp_path)]
        )
        assert response.exit_code == 0, response.stdout
        worker.join(timeout=10)
        assert not worker.is_alive() and results[0][1] == State.COMPLETED
    finally:
        if worker.is_alive() and ids:
            (tmp_path / ids[0] / "cancel.request").touch()
            worker.join(timeout=10)


def test_oversized_checklist_does_not_hide_unchecked_items(tmp_path, monkeypatch):
    from engineering_bench.supervisor_config import SupervisorConfig

    content = "- [x] done\n" + "x" * 16000 + "\n- [ ] hidden at end\n"
    monkeypatch.setattr(
        "engineering_bench.runner.fake_actions",
        lambda: [
            {"name": "write_file", "arguments": {"path": "CHECKLIST.md", "content": content}},
            {"name": "__final__", "content": "done"},
        ],
    )
    task = trusted_smoke().model_copy(
        update={
            "supervisor": SupervisorConfig(mode="checklist", checklist_path="CHECKLIST.md"),
            "max_generated_tokens": 10000,
        }
    )
    run_id, state = run(task, Model(id="fake"), tmp_path)
    assert state == State.FAILED
    summary = json.loads((tmp_path / run_id / "metrics/summary.json").read_text())
    assert summary["failure_category"] == "supervisor"
    assert "16000-byte" in summary["failure"]


def test_supervisor_yaml_can_be_embedded_in_experiment(tmp_path):
    from engineering_bench.experiments import load

    cfg = tmp_path / "supervised.yaml"
    cfg.write_text(
        "name: supervised\nmodels: [fake]\ntasks: [smoke]\nbackend: local\nsupervisor:\n  mode: checklist\n  checklist_path: CHECKLIST.md\n  max_reprompts: 1\n"
    )
    experiment_id = create(cfg, tmp_path)
    data = load(experiment_id, tmp_path)
    assert data["config"]["supervisor"]["mode"] == "checklist"
    result = resume(experiment_id, tmp_path)
    summary = json.loads(
        (tmp_path / result["runs"][0]["run_id"] / "metrics/summary.json").read_text()
    )
    assert summary["supervisor_reprompts"] == 1
