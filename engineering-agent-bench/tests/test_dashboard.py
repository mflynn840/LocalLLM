import json

from engineering_bench.core import State, Store
from engineering_bench.dashboard import (
    experiment_index,
    experiment_overview,
    overview,
    run_detail,
    settings,
    start_background,
)


def test_dashboard_reads_run_summary_logs_and_loop_signal(tmp_path):
    store = Store(tmp_path)
    run_id = "a" * 32
    directory = tmp_path / run_id
    (directory / "metrics").mkdir(parents=True)
    (directory / "logs").mkdir()
    store.create(run_id, "smoke", "fake", directory)
    store.transition(run_id, State.VALIDATING)
    store.db.close()
    (directory / "metrics/summary.json").write_text(
        json.dumps({"state": "VALIDATING", "generated_tokens": 20, "agent_wall_seconds": 4})
    )
    events = [{"name": "command", "arguments": {"command": "pytest"}}] * 3
    (directory / "logs/tools.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events)
    )
    rows = overview(tmp_path)["runs"]
    assert rows[0]["tokens_per_second"] == 5
    assert rows[0]["loop"]["suspected_loop"] is True
    assert len(run_detail(tmp_path, run_id)["tool_events"]) == 3
    assert run_detail(tmp_path, run_id)["artifact_requirements"] == {}
    (directory / "logs" / "commands").mkdir()
    (directory / "logs" / "commands" / "agent.log").write_text(
        '{"type":"item.completed","item":{"type":"agent_message","text":"working"}}\n'
        '{"type":"item.completed","item":{"type":"command_execution","command":"pytest","aggregated_output":"ok"}}\n'
    )
    assert "agent_message" in run_detail(tmp_path, run_id)["external_command_output"]
    assert [item["role"] for item in run_detail(tmp_path, run_id)["chat"]] == ["agent", "terminal"]


def test_dashboard_settings_expose_task_supervisors():
    configured = settings()
    task_ids = {task["id"] for task in configured["tasks"]}
    assert "impossible_spec" in task_ids
    assert configured["supervisors"]["rules"]["mode"] == "rules"


def test_experiment_pages_only_return_their_manifest_runs(tmp_path):
    store = Store(tmp_path)
    first, second = "c" * 32, "d" * 32
    for run_id in (first, second):
        directory = tmp_path / run_id
        directory.mkdir()
        store.create(run_id, "smoke", "fake", directory)
    store.db.close()
    experiment = tmp_path / "experiments" / ("e" * 32)
    experiment.mkdir(parents=True)
    (experiment / "experiment.json").write_text(
        json.dumps(
            {
                "id": "e" * 32,
                "config": {"name": "only-first"},
                "runs": [{"run_id": first, "state": "PENDING"}],
            }
        )
    )
    detail = experiment_overview(tmp_path, "e" * 32)
    assert [row["id"] for row in detail["runs"]] == [first]
    assert experiment_index(tmp_path)["experiments"][0]["name"] == "only-first"


def test_background_state_writes_pid_without_access_token(tmp_path, monkeypatch):
    class Process:
        pid = 1234

    monkeypatch.setattr(
        "engineering_bench.dashboard.subprocess.Popen", lambda *args, **kwargs: Process()
    )
    pid = start_background(tmp_path, "0.0.0.0", 8765)
    assert pid == 1234
    assert (tmp_path / "dashboard.pid").read_text().strip() == "1234"
    assert not (tmp_path / "dashboard.token").exists()
