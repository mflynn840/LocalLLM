from __future__ import annotations

import pytest

from engineering_bench.workspace_snapshot import copy_filtered_workspace, is_excluded


def test_snapshot_exclusion_matches_root_and_nested_cache_directories():
    patterns = [".venv/**", "**/__pycache__/**", "data/**"]
    assert is_excluded(".venv/bin/python", patterns)
    assert is_excluded(".venv", patterns)
    assert is_excluded("src/pkg/__pycache__/module.pyc", patterns)
    assert is_excluded("data/coco2017/train2017/image.jpg", patterns)
    assert not is_excluded("artifacts/hef/model.hef", patterns)


def test_filtered_snapshot_skips_runtime_data_but_keeps_submission_outputs(tmp_path):
    source = tmp_path / "workspace"
    source.mkdir()
    (source / "src").mkdir()
    (source / "src/model.py").write_text("model source")
    (source / "artifacts/hef").mkdir(parents=True)
    (source / "artifacts/hef/model.hef").write_bytes(b"deployment")
    (source / "reports").mkdir()
    (source / "reports/environment_setup.json").write_text('{"status":"passed"}')
    (source / "data/train2017").mkdir(parents=True)
    (source / "data/train2017/large.jpg").write_bytes(b"dataset")
    (source / ".cache").mkdir()
    (source / ".cache/uv-cache").write_bytes(b"cache")
    (source / ".venv/bin").mkdir(parents=True)
    (source / ".venv/bin/python").symlink_to("/usr/bin/python3")
    (source / "src/__pycache__").mkdir()
    (source / "src/__pycache__/model.pyc").write_bytes(b"bytecode")

    snapshot = tmp_path / "snapshot"
    copy_filtered_workspace(
        source,
        snapshot,
        [
            ".venv/**",
            ".cache/**",
            "data/**",
            "__pycache__/**",
            "**/__pycache__/**",
        ],
    )

    assert (snapshot / "src/model.py").read_text() == "model source"
    assert (snapshot / "artifacts/hef/model.hef").read_bytes() == b"deployment"
    assert (snapshot / "reports/environment_setup.json").is_file()
    assert not (snapshot / "data").exists()
    assert not (snapshot / ".cache").exists()
    assert not (snapshot / ".venv").exists()
    assert not (snapshot / "src/__pycache__").exists()


def test_filtered_snapshot_rejects_unexcluded_symlinks_and_cleans_partial_copy(tmp_path):
    source = tmp_path / "workspace"
    source.mkdir()
    (source / "safe.txt").write_text("safe")
    (source / "escape").symlink_to(tmp_path / "outside")
    destination = tmp_path / "snapshot"

    with pytest.raises(ValueError, match="symbolic link"):
        copy_filtered_workspace(source, destination, [])

    assert not destination.exists()
