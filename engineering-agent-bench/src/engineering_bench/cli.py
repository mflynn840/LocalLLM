from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from pathlib import Path

import typer
import yaml

from . import experiments
from .core import ROOT, Model, State, Store, discover, new_id, validate
from .core import validate_model as check_model
from .runner import run

app = typer.Typer(no_args_is_help=True)
tasks = typer.Typer(no_args_is_help=True)
models = typer.Typer(no_args_is_help=True)
run_app = typer.Typer(no_args_is_help=True, invoke_without_command=True)
app.add_typer(tasks, name="tasks")
app.add_typer(models, name="models")
app.add_typer(run_app, name="run")
experiment_app = typer.Typer(no_args_is_help=True)
app.add_typer(experiment_app, name="experiment")


@app.command("dashboard")
def dashboard(
    output: Path = typer.Option(ROOT / "runs"),
    host: str = typer.Option("127.0.0.1", help="Bind address"),
    port: int = typer.Option(8765, min=1, max=65535),
    allow_lan: bool = typer.Option(False, help="Bind 0.0.0.0 for a trusted LAN"),
    background: bool = typer.Option(
        False, "--background", "-b", help="Run as a background process"
    ),
) -> None:
    """Serve a live run and experiment dashboard."""
    from .dashboard import serve, start_background

    if allow_lan:
        if host != "127.0.0.1":
            raise typer.BadParameter("--allow-lan cannot be combined with --host")
        host = "0.0.0.0"
    if background:
        pid = start_background(output, host, port)
        typer.echo(f"Dashboard started (PID {pid}): http://{host}:{port}/")
        return
    try:
        serve(output, host, port)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error


def get_model(name: str) -> Model:
    if not name or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name
    ):
        raise typer.BadParameter("invalid model identifier")
    path = ROOT / "configs" / "models" / f"{name}.yaml"
    if not path.is_file():
        raise typer.BadParameter(f"unknown model {name}")
    return Model.model_validate(yaml.safe_load(path.read_text()))


@tasks.command("list")
def list_tasks() -> None:
    for task in discover().values():
        typer.echo(f"{task.id}\t{task.version}\t{task.name}")


@tasks.command("validate")
def validate_task(
    task_id: str,
    check_environment: bool = typer.Option(
        False, "--check-environment", help="Probe Docker, images, and declared runtime dependencies"
    ),
) -> None:
    task = discover().get(task_id)
    if task is None:
        raise typer.BadParameter(f"unknown task {task_id}")
    errors = validate(task, check_environment=check_environment)
    if errors:
        typer.echo("\n".join(errors), err=True)
        raise typer.Exit(1)
    typer.echo("Task configuration valid")


@models.command("list")
def list_models() -> None:
    for path in sorted((ROOT / "configs/models").glob("*.yaml")):
        typer.echo(path.stem)


@models.command("validate")
def validate_model(
    model_id: str,
    connect: bool = typer.Option(False, help="Also query the server's models endpoint"),
) -> None:
    model = get_model(model_id)
    errors = check_model(model)
    if errors:
        raise typer.BadParameter("; ".join(errors))
    if model.backend == "openai" and model.endpoint and connect:
        import httpx

        headers = (
            {"Authorization": "Bearer " + os.environ[model.api_key_env]}
            if model.api_key_env
            else {}
        )
        try:
            response = httpx.get(
                model.endpoint.rstrip("/") + "/models",
                headers=headers,
                timeout=model.timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise typer.BadParameter(
                f"server connectivity check failed: {type(exc).__name__}"
            ) from None
        if model.tokenizer_endpoint:
            from .qwen_tokenizer import configured_counter

            try:
                count = configured_counter(model).count(
                    [{"role": "user", "content": "Tokenizer connectivity check."}]
                )
            except Exception as exc:  # noqa: BLE001 - keep tokenizer failures free of endpoint/key data
                raise typer.BadParameter(
                    f"exact tokenizer connectivity check failed: {type(exc).__name__}"
                ) from None
            typer.echo(f"Exact tokenizer ready ({count} prompt tokens)")
        typer.echo("Model configuration valid; models endpoint is reachable")
        return
    typer.echo("Model configuration valid (server availability not checked)")


@run_app.callback()
def run_task(
    ctx: typer.Context,
    model: str = typer.Option("fake"),
    task: str = typer.Option("smoke"),
    agent: str = typer.Option("native", help="Agent configuration name"),
    supervisor: str | None = typer.Option(None, help="Supervisor name or YAML file"),
    backend: str = typer.Option(
        "docker", help="Execution backend name; local is trusted workloads only"
    ),
    profile: str | None = typer.Option(None, help="Name in configs/profiles"),
    output: Path = typer.Option(ROOT / "runs"),
) -> None:
    if ctx.invoked_subcommand:
        return
    definition = discover().get(task)
    if definition is None:
        raise typer.BadParameter(f"unknown task {task}")
    overrides: dict[str, object] = {"execution_backend": backend}
    if supervisor:
        overrides["supervisor"] = experiments.supervisor_config(supervisor)
    if profile:
        if any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
            for c in profile
        ):
            raise typer.BadParameter("invalid profile identifier")
        profile_path = ROOT / "configs/profiles" / f"{profile}.yaml"
        if not profile_path.is_file():
            raise typer.BadParameter(f"unknown profile {profile}")
        chosen = experiments.Profile.model_validate(yaml.safe_load(profile_path.read_text()))
        overrides["benchmark_mode"] = chosen.mode
        for key, target in (
            ("max_generated_tokens", "max_generated_tokens"),
            ("max_wall_time_seconds", "timeout_seconds"),
            ("max_tool_calls", "max_tool_calls"),
            ("max_input_bytes", "max_input_bytes"),
            ("max_inference_requests", "max_inference_requests"),
        ):
            value = getattr(chosen, key)
            if value is not None:
                overrides[target] = value
    definition = definition.model_copy(update=overrides)

    def announce(run_id: str) -> None:
        typer.echo(f"Run: {run_id}")

    run_id, state = run(
        definition,
        get_model(model),
        output,
        on_created=announce,
        agent=experiments.agent_config(agent),
    )
    typer.echo(f"{run_id} {state}")
    if state != State.COMPLETED:
        raise typer.Exit(1)


@run_app.command("inspect")
def inspect_run(run_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    store = Store(output)
    try:
        typer.echo(json.dumps(store.get(run_id), indent=2))
    finally:
        store.db.close()


@run_app.command("cancel")
def cancel_run(run_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    store = Store(output)
    try:
        record = store.get(run_id)
        if record["state"] != State.RUNNING:
            raise typer.BadParameter("only an active RUNNING run can be cancelled")
        (Path(record["directory"]) / "cancel.request").touch()
        typer.echo(
            "Cancellation requested; a running inference request may need to time out first."
        )
    finally:
        store.db.close()


@run_app.command("review")
def review_run(run_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    """Show a pending manual supervisor request."""
    store = Store(output)
    try:
        record = store.get(run_id)
        try:
            request = json.loads(
                (Path(record["directory"]) / "supervisor/request.json").read_text()
            )
        except (OSError, ValueError):
            raise typer.BadParameter("no manual review is pending") from None
        typer.echo(json.dumps(request, indent=2))
    finally:
        store.db.close()


@run_app.command("supervise")
def supervise_run(
    run_id: str,
    message: str | None = typer.Option(None, help="Instruction to send to the agent"),
    finish: bool = typer.Option(False, help="Finish without another reprompt"),
    output: Path = typer.Option(ROOT / "runs"),
) -> None:
    """Respond to a pending manual supervisor review."""
    from .supervisor import submit_manual

    store = Store(output)
    try:
        record = store.get(run_id)
        if record["state"] != State.RUNNING:
            raise typer.BadParameter("run is not active")
        try:
            run_dir = Path(record["directory"])
            config = yaml.safe_load((run_dir / "resolved_config.yaml").read_text())
            max_chars = config["task"]["supervisor"]["max_feedback_chars"]
            submit_manual(run_dir, message, finish, max_chars)
        except (OSError, ValueError) as exc:
            raise typer.BadParameter(f"cannot submit supervisor response: {exc}") from None
        typer.echo("Supervisor response submitted.")
    finally:
        store.db.close()


@experiment_app.command("run")
def experiment_run(config: Path, output: Path = typer.Option(ROOT / "runs")) -> None:
    experiment_id = experiments.create(config, output)
    typer.echo(f"Experiment: {experiment_id}")
    result = experiments.resume(experiment_id, output)
    typer.echo(json.dumps(result, indent=2))
    if any(item["state"] != State.COMPLETED for item in result["runs"]):
        raise typer.Exit(1)


@experiment_app.command("status")
def experiment_status(experiment_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    typer.echo(json.dumps(experiments.load(experiment_id, output), indent=2))


@experiment_app.command("resume")
def experiment_resume(experiment_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    result = experiments.resume(experiment_id, output)
    typer.echo(json.dumps(result, indent=2))
    if any(item["state"] != State.COMPLETED for item in result["runs"]):
        raise typer.Exit(1)


@experiment_app.command("cancel")
def experiment_cancel(experiment_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    experiments.cancel(experiment_id, output)
    typer.echo("Experiment cancellation requested.")


@run_app.command("list")
def list_runs(output: Path = typer.Option(ROOT / "runs")) -> None:
    store = Store(output)
    try:
        store.db.row_factory = __import__("sqlite3").Row
        records = [
            dict(row) for row in store.db.execute("SELECT * FROM runs ORDER BY created DESC")
        ]
        typer.echo(json.dumps(records, indent=2))
    finally:
        store.db.close()


@app.command("compare")
def compare(
    experiment: str = typer.Option(...),
    rank_by: str = typer.Option(
        "quality", help="quality, completion, tokens, hour, energy, or vram"
    ),
    output: Path = typer.Option(ROOT / "runs"),
) -> None:
    board = experiments.leaderboard(experiments.rows(experiment, output))
    fields = {
        "quality": "mean",
        "tokens": "mean_score_per_generated_token",
        "hour": "mean_score_per_hour",
        "energy": "mean_score_per_device_joule",
        "vram": "mean_score_per_peak_device_vram_mib",
    }
    if rank_by == "completion":
        for item in board:
            item["completion_rate"] = (
                item["verified_passed"] / item["verified_evaluated"]
                if item["verified_evaluated"]
                else None
            )
        field = "completion_rate"
    elif rank_by in fields:
        field = fields[rank_by]
    else:
        raise typer.BadParameter(
            "rank-by must be quality, completion, tokens, hour, energy, or vram"
        )
    board.sort(key=lambda item: (item.get(field) is not None, item.get(field) or 0), reverse=True)
    typer.echo(json.dumps(board, indent=2))


@app.command("evaluate")
def evaluate_run(run_id: str, output: Path = typer.Option(ROOT / "runs")) -> None:
    """Re-evaluate an unchanged submission using its configured independent evaluator."""
    from .artifacts import FileArtifactStore
    from .core import TERMINAL_STATES, Task
    from .evaluation import evaluate as evaluate_submission
    from .scheduler import ExclusiveScheduler

    scheduler = ExclusiveScheduler(output)
    scheduler.acquire()
    store = Store(output)
    try:
        record = store.get(run_id)
        if record["state"] not in TERMINAL_STATES:
            raise typer.BadParameter("run is not in a terminal state")
        directory = Path(record["directory"])
        snapshot = directory / "artifacts/submission"
        if not FileArtifactStore().verify(snapshot, directory / "artifact_manifest.json"):
            raise typer.BadParameter("submission differs from its recorded manifest")
        config = yaml.safe_load((directory / "resolved_config.yaml").read_text())
        task = Task.model_validate(config["task"])
        result = evaluate_submission(
            task,
            snapshot,
            directory,
        )
        target = directory / "evaluation" / f"recheck-{new_id()}.json"
        target.write_text(json.dumps(result, indent=2))
        typer.echo(str(target))
    finally:
        store.db.close()
        scheduler.release()


environment_app = typer.Typer(no_args_is_help=True)
app.add_typer(environment_app, name="environment")


@environment_app.command("doctor")
def environment_doctor() -> None:
    """Check the default local Docker environment and report GPU discovery."""
    from .gpu import amd, nvidia

    docker = shutil.which("docker")
    available = False
    if docker:
        try:
            available = (
                subprocess.run(
                    [docker, "info", "--format", "{{.ServerVersion}}"],
                    capture_output=True,
                    timeout=5,
                    check=False,
                ).returncode
                == 0
            )
        except (OSError, subprocess.SubprocessError):
            available = False
    typer.echo(
        json.dumps(
            {
                "python": platform.python_version(),
                "docker_available": available,
                "nvidia": nvidia(),
                "amd": amd(),
            },
            indent=2,
        )
    )
    if not available:
        raise typer.Exit(1)


@app.command("report")
def report_run(
    identifier: str,
    experiment: bool = typer.Option(False),
    output: Path = typer.Option(ROOT / "runs"),
) -> None:
    if experiment:
        typer.echo(str(experiments.make_report(identifier, output)))
    else:
        store = Store(output)
        try:
            record = store.get(identifier)
            path = Path(record["directory"]) / "report.html"
            if not path.exists():
                raise typer.BadParameter("run has no report")
            typer.echo(str(path))
        finally:
            store.db.close()


@app.command("export")
def export(
    experiment: str = typer.Option(...),
    format: str = typer.Option("csv", help="csv or json"),
    destination: Path | None = typer.Option(None),
    output: Path = typer.Option(ROOT / "runs"),
) -> None:
    if format not in ("csv", "json"):
        raise typer.BadParameter("format must be csv or json")
    target = destination or (output / "experiments" / experiment / f"export.{format}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if format == "csv":
        experiments.export(experiment, output, target)
    else:
        target.write_text(json.dumps(experiments.rows(experiment, output), indent=2))
    typer.echo(str(target))


if __name__ == "__main__":
    app()
