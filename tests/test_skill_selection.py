import importlib.util
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "services/openhands/skill_selection.py"
spec = importlib.util.spec_from_file_location("skill_selection", SOURCE)
selection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selection)


SKILLS = [
    {"name": "dataset-validation", "description": "Validate dataset splits and detect data leakage."},
    {"name": "frontend-visual-testing", "description": "Test browser rendering and responsive layout."},
    {"name": "computer-vision", "description": "Inspect image geometry color order and coordinate transforms."},
    {"name": "systematic-debugging", "description": "Reproduce failures trace errors and verify fixes."},
    {"name": "verification-before-completion", "description": "Verify requested work before reporting completion."},
]


class SkillSelectionTests(unittest.TestCase):
    def test_sentence_final_callers_selects_semantic_provider(self):
        result = selection.select_mcp_servers({'serena': {'enabled': True}}, 'Find the callers.', [])
        self.assertIn('serena', result)

    def test_explicit_provider_requests_survive_punctuation_and_disabled_remains_disabled(self):
        config = {name: {'enabled': True} for name in ('serena', 'context7', 'npm-playwright-mcp')}
        for query, expected in (('Use Serena.', 'serena'), ('Use Context7.', 'context7'), ('Use Playwright.', 'npm-playwright-mcp')):
            self.assertIn(expected, selection.select_mcp_servers(config, query, []))
        config['serena']['enabled'] = False
        self.assertNotIn('serena', selection.select_mcp_servers(config, 'Use Serena.', []))
    def test_dataset_leakage_request_selects_dataset_validation(self):
        result = selection.rank_skills(SKILLS, "Check whether training and test IDs leak across dataset splits")
        self.assertEqual(result[0], "dataset-validation")
        self.assertIn("verification-before-completion", result)

    def test_visual_browser_request_selects_frontend_visual_testing(self):
        result = selection.rank_skills(SKILLS, "Check browser rendering in a narrow responsive viewport")
        self.assertEqual(result[0], "frontend-visual-testing")

    def test_unmatched_request_keeps_safe_verification_candidate(self):
        result = selection.rank_skills(SKILLS, "xyzzy qwerty")
        self.assertEqual(result, ["verification-before-completion"])

    def test_mcp_selection_keeps_core_tools_and_adds_only_relevant_browser(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "local-memory", "local-web-search",
            "context7", "npm-playwright-mcp", "npm-browsermcp-mcp", "serena")}
        result = selection.select_mcp_servers(
            config, "Check the frontend browser rendering at a narrow viewport",
            ["frontend-visual-testing"],
        )
        self.assertEqual(set(result), {"local-file-edit", "local-repo-context", "npm-playwright-mcp"})

    def test_docs_selection_is_current_and_version_specific(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "context7", "local-web-search")}
        result = selection.select_mcp_servers(
            config, "Find current version-specific API documentation for the FastAPI library",
            ["backend-development"],
        )
        self.assertIn("context7", result)
        self.assertNotIn("local-web-search", result)

    def test_semantic_reference_tasks_select_serena(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "serena")}
        result = selection.select_mcp_servers(
            config, "Find all symbol references and callers of resolve_allowed_path",
            ["repository-exploration"],
        )
        self.assertIn("serena", result)


if __name__ == "__main__":
    unittest.main()
