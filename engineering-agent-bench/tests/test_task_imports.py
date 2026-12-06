from engineering_bench.core import ROOT, discover, validate


def _normalize_workspace_asset_links(text: str) -> str:
    return text.replace("](assets/", "](")


def test_imported_task_materials_have_public_checklists_and_evaluators():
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
        assert task.ready
        original_prompt = (source / original / "task.md").read_text()
        source_body = original_prompt.rsplit("\n\n![", maxsplit=1)[0]
        delivered_text = (task.path / "PROMPT.md").read_text() + (
            task.path / "REQUIREMENTS.md"
        ).read_text()
        normalized_source = _normalize_workspace_asset_links(source_body)
        normalized_delivery = _normalize_workspace_asset_links(delivered_text)
        if task_id == "multifile_debugging":
            # This task was expanded from a short source brief into a
            # reproducible framework-independent benchmark. Check every
            # original symptom survived that refinement without requiring
            # the old prose to be duplicated verbatim.
            preserved_symptoms = (
                "rectangular images",
                "PyTorch/ONNX disagreement",
                "overlap filtering",
                "track-ID changes",
                "asynchronous timing",
                "batch-size-dependent metrics",
                "configuration overrides",
                "video memory use",
            )
            assert all(symptom in normalized_delivery for symptom in preserved_symptoms)
        else:
            assert normalized_source in normalized_delivery
        assert (task.path / "CHECKLIST.md").is_file()
        assert task.evaluator
        setup_script = task.path / "environment/setup.sh"
        assert setup_script.is_file() and setup_script.stat().st_mode & 0o111
        assert (task.path / "environment/base-image.lock").is_file()
        assert (ROOT / "private_evaluation" / directory / "eval.md").read_bytes() == (
            source / original / "eval.md"
        ).read_bytes()
        assert not any("draft" in error for error in validate(task))


def test_generated_heavy_artifacts_are_ignored_by_git():
    rules = (ROOT / ".gitignore").read_text()
    for pattern in (
        "**/node_modules/",
        "**/*.stl",
        "**/*.3mf",
        "**/*.onnx",
        "**/*.pt",
        "**/*.mp4",
    ):
        assert pattern in rules


def test_defect_manifest_is_not_in_public_task():
    public = ROOT / "tasks/04_multifile_debugging"
    assert not any(
        "Private evaluator answer key" in p.read_text(errors="replace")
        for p in public.rglob("*.md")
    )
    assert (ROOT / "private_evaluation/04_multifile_debugging/eval.md").is_file()
