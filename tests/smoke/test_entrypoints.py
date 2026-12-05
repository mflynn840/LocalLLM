"""Basic startup checks for maintained command-line entry points."""


def test_openhands_exec_help(run_python):
    result = run_python("scripts/openhands-exec", "--help")
    assert result.returncode == 0, result.stderr
    assert "Run a command" in result.stdout


def test_openhands_capabilities_help(run_python):
    result = run_python("services/openhands/openhands_capabilities.py", "--help")
    assert result.returncode == 0, result.stderr
    assert "tree" in result.stdout


def test_model_router_help(run_python):
    result = run_python("scripts/models/prepare-openwebui-router.py", "--help")
    assert result.returncode == 0, result.stderr
    assert "context" in result.stdout.lower()
