from pathlib import Path


def test_shared_module_loader_uses_repository_relative_paths(repo_root, load_module):
    module = load_module("fixture_under_test", "services", "openhands", "skill_selection.py")

    assert Path(module.__file__).resolve() == repo_root / "services/openhands/skill_selection.py"
    assert callable(module.rank_skills)


def test_shared_module_loader_supports_extensionless_python_scripts(repo_root, load_module):
    module = load_module("extensionless_script", "scripts", "openhands-exec")

    assert Path(module.__file__).resolve() == repo_root / "scripts/openhands-exec"
    assert callable(module.main)
