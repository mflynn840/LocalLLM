from engineering_bench.core import ROOT, discover, validate


def test_imported_task_materials_and_draft_guard():
    tasks = discover()
    mapping = {
        "robotics_isaac": ("robotics", "01_robotics_isaac"),
        "parametric_cad": ("3d_printing", "02_parametric_cad"),
        "yolo26_hailo": ("yolo", "03_yolo26_hailo"),
        "multifile_debugging": ("bug_fix", "04_multifile_debugging"),
        "factory_game": ("ui", "05_factory_game"),
    }
    source = ROOT.parent / "task-benchmark"
    for task_id, (original, directory) in mapping.items():
        task = tasks[task_id]
        assert not task.ready
        assert (task.path / "PROMPT.md").read_bytes() == (
            source / original / "task.md"
        ).read_bytes()
        assert (ROOT / "private_evaluation" / directory / "eval.md").read_bytes() == (
            source / original / "eval.md"
        ).read_bytes()
        assert any("draft" in error for error in validate(task))


def test_defect_manifest_is_not_in_public_task():
    public = ROOT / "tasks/04_multifile_debugging"
    assert not any(
        "Private evaluator answer key" in p.read_text(errors="replace")
        for p in public.rglob("*.md")
    )
    assert (ROOT / "private_evaluation/04_multifile_debugging/eval.md").is_file()
