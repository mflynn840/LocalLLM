from types import SimpleNamespace

import pytest

from engineering_bench import sandbox_eval


@pytest.mark.parametrize(("policy", "expected_mode"), [("none", "none"), ("allowed", "bridge")])
def test_python_worker_applies_explicit_network_policy(
    tmp_path, monkeypatch, policy, expected_mode
):
    snapshot = tmp_path / "submission"
    snapshot.mkdir()
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        kwargs["stdout"].write('BENCH_RESULT={"ok":true}\n')
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(sandbox_eval.subprocess, "run", fake_run)
    monkeypatch.setattr(sandbox_eval, "remove_container", lambda _name: None)

    result = sandbox_eval.run_python_worker(
        snapshot,
        "test-image",
        "print('worker')",
        {},
        network_policy=policy,
    )

    command = captured["command"]
    network_index = command.index("--network")
    assert command[network_index + 1] == expected_mode
    assert result == {"ok": True}
