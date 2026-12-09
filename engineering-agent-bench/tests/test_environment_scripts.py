import hashlib
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_hailo_lock_script_records_filenames_and_hashes_only(tmp_path):
    packages = {
        "HAILO_DFC_WHEEL_PATH": (
            "hailo_dataflow_compiler-3.34.0-py3-none-linux_x86_64.whl",
            b"private compiler wheel",
        ),
        "HAILORT_DEB_PATH": ("hailort_4.24.0_arm64.deb", b"private runtime package"),
        "HAILORT_DRIVER_DEB_PATH": (
            "hailort-pcie-driver_4.24.0_all.deb",
            b"private driver package",
        ),
    }
    environment = os.environ.copy()
    for variable, (filename, contents) in packages.items():
        package = tmp_path / filename
        package.write_bytes(contents)
        environment[variable] = str(package)
    lock = tmp_path / "vendor-packages.lock"
    script = ROOT / "tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh"

    result = subprocess.run(
        [str(script), "--output", str(lock)],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    lines = {
        fields[0]: (fields[1], fields[2])
        for line in lock.read_text().splitlines()
        if line and not line.startswith("#")
        for fields in [line.split()]
    }
    assert set(lines) == set(packages)
    for variable, (filename, contents) in packages.items():
        assert lines[variable] == (filename, hashlib.sha256(contents).hexdigest())
        assert contents.decode() not in lock.read_text()

    original = lock.read_bytes()
    result = subprocess.run(
        [str(script), "--output", str(lock)],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert lock.read_bytes() == original


def test_all_task_setup_scripts_are_shell_syntax_valid_and_executable():
    scripts = sorted((ROOT / "tasks").glob("*/environment/setup.sh"))
    assert len(scripts) == 6
    for script in scripts:
        assert script.stat().st_mode & 0o111
        subprocess.run(["bash", "-n", str(script)], check=True)

    lock_script = ROOT / "tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh"
    verify_script = ROOT / "tasks/01_robotics_isaac/environment/verify.sh"
    jetson_script = ROOT / "tasks/03_yolo26_hailo/environment/setup_jetson.sh"
    assert lock_script.stat().st_mode & 0o111
    assert jetson_script.stat().st_mode & 0o111
    assert verify_script.stat().st_mode & 0o111
    subprocess.run(["bash", "-n", str(lock_script)], check=True)
    subprocess.run(["bash", "-n", str(jetson_script)], check=True)
    subprocess.run(["bash", "-n", str(verify_script)], check=True)


def test_each_engineering_starter_contains_agent_runnable_environment_scaffold():
    task_ids = (
        "01_robotics_isaac",
        "02_parametric_cad",
        "03_yolo26_hailo",
        "04_multifile_debugging",
        "05_factory_game",
    )
    required = (
        "Dockerfile",
        "README.md",
        "base-image.lock",
        "setup.sh",
        "verify.sh",
    )
    for task_id in task_ids:
        environment = ROOT / "tasks" / task_id / "starter/environment"
        for name in required:
            assert (environment / name).is_file(), f"{task_id} missing {name}"
        for name in ("setup.sh", "verify.sh"):
            script = environment / name
            assert script.stat().st_mode & 0o111
            subprocess.run(["bash", "-n", str(script)], check=True)
        readme = (environment / "README.md").read_text().lower()
        assert all(
            phrase in readme for phrase in ("dockerfile", "setup.sh", "verify.sh", "clean", "lock")
        )
        assert (environment / "base-image.lock").read_text().strip() in (
            environment / "Dockerfile"
        ).read_text()
        for ignore_name in (".gitignore", ".dockerignore"):
            ignore = (ROOT / "tasks" / task_id / "starter" / ignore_name).read_text()
            lowered = ignore.lower()
            for pattern in (
                "node_modules",
                "datasets",
                "checkpoints",
                ".venv",
                "*.pt",
                "*.onnx",
                "*.hef",
            ):
                assert pattern in lowered, f"{task_id}/{ignore_name} lacks {pattern}"


def test_hailo_environment_declares_arm64_jetson_and_tracks_no_vendor_payloads():
    starter = ROOT / "tasks/03_yolo26_hailo/starter"
    readme = (starter / "environment/README.md").read_text().lower()
    lock = (starter / "environment/dependencies.lock").read_text().lower()
    assert "linux/arm64" in readme
    assert "aarch64" in readme
    assert "deployment_architecture=linux/arm64" in lock
    assert "linux_x86_64" in (starter / "environment/Dockerfile").read_text()
    assert not list(starter.rglob("*.whl"))
    assert not list(starter.rglob("*.deb"))
    assert "/hailo/" in (ROOT.parent / ".gitignore").read_text()


def test_qwen4_heretic_full_suite_configs_are_well_formed():
    import yaml

    from engineering_bench.core import Model
    from engineering_bench.experiments import Experiment

    model_data = yaml.safe_load((ROOT / "configs/models/qwen4_heretic.yaml").read_text())
    model = Model.model_validate(model_data)
    assert model.model == "qwen4-35b-a3b-heretic"
    assert model.endpoint == "http://127.0.0.1:4001/v1"
    assert model.api_key_env == "LITELLM_MASTER_KEY"
    assert model.context_window_tokens == 250000
    assert model.context_window_bytes is None
    assert model.output_reserve_bytes is None
    assert model.output_reserve_tokens == 8192
    assert model.prompt_safety_margin_tokens == 0
    assert model.tokenizer_endpoint == "http://127.0.0.1:18102/v1/chat/completions/count_tokens"
    assert model.tokenizer_api_key_env == "LLAMA_API_KEY"
    assert model.max_tokens == 8192
    assert model.quantization == "Q6_K"
    assert model.temperature == 0.4
    assert model.top_p == 0.95
    assert model.top_k == 20
    assert model.presence_penalty == 0.3

    experiment_data = yaml.safe_load(
        (ROOT / "configs/experiments/qwen4_heretic_full_suite.yaml").read_text()
    )
    experiment = Experiment.model_validate(experiment_data)
    assert experiment.tasks == [
        "robotics_isaac",
        "parametric_cad",
        "yolo26_hailo",
        "multifile_debugging",
        "factory_game",
    ]
    assert experiment.models == ["qwen4_heretic"]
    assert experiment.repetitions == 1
    assert experiment.max_concurrent_runs == 1
    assert experiment.profile.max_input_bytes == 250000000
    assert experiment.profile.max_generated_tokens == 1000000
    assert experiment.max_run_retries == 3


def test_every_engineering_task_requires_and_scores_environment_setup():
    from engineering_bench.core import discover

    tasks = discover()
    for task_id in (
        "robotics_isaac",
        "parametric_cad",
        "yolo26_hailo",
        "multifile_debugging",
        "factory_game",
    ):
        task = tasks[task_id]
        criterion = task.scoring_rubric["environment_reproducibility"]
        assert task.requires_environment_setup
        assert criterion.weight == criterion.max_points == 10
        assert criterion.gate
