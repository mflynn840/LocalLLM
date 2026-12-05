import hashlib
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_hailo_lock_script_records_filenames_and_hashes_only(tmp_path):
    packages = {
        "HAILO_DFC_WHEEL_PATH": ("hailo-dfc.whl", b"private compiler wheel"),
        "HAILORT_WHEEL_PATH": ("hailort.whl", b"private runtime wheel"),
        "HAILORT_DEB_PATH": ("hailort.deb", b"private runtime package"),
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
    assert lock_script.stat().st_mode & 0o111
    assert verify_script.stat().st_mode & 0o111
    subprocess.run(["bash", "-n", str(lock_script)], check=True)
    subprocess.run(["bash", "-n", str(verify_script)], check=True)
