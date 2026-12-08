from engineering_bench.core import ROOT, discover, validate


def test_task_packages_have_agent_facing_designs_and_evaluators():
    for task in discover().values():
        assert task.ready
        assert (task.path / "DESIGN.md").is_file()
        assert (task.path / "CHECKLIST.md").is_file()
        assert task.evaluator
        if task.requires_environment_setup:
            setup_script = task.path / "environment/setup.sh"
            assert setup_script.is_file() and setup_script.stat().st_mode & 0o111
            assert (task.path / "environment/base-image.lock").is_file()
        assert not any("draft" in error for error in validate(task))


def test_legacy_task_benchmark_tree_was_retired():
    assert not (ROOT.parent / "task-benchmark").exists()


def test_generated_heavy_artifacts_are_ignored_by_git():
    rules = (ROOT / ".gitignore").read_text()
    for pattern in ("**/node_modules/", "**/*.stl", "**/*.3mf", "**/*.onnx", "**/*.pt", "**/*.mp4"):
        assert pattern in rules


def test_defect_manifest_is_not_in_public_task():
    public = ROOT / "tasks/04_multifile_debugging"
    assert not any(
        "Private evaluator answer key" in p.read_text(errors="replace")
        for p in public.rglob("*.md")
    )
    assert (ROOT / "private_evaluation/04_multifile_debugging/eval.md").is_file()
