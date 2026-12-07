import unittest
from types import SimpleNamespace
from tests.support import load_repo_module


selection = load_repo_module("skill_selection", "services", "openhands", "skill_selection.py")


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
        config = {name: {'enabled': True} for name in ('serena', 'context7', 'npm-playwright-mcp', 'lazy-tools', 'mlflow')}
        for query, expected in (
            ('Use Serena.', 'serena'), ('Use Context7.', 'context7'),
            ('Use Playwright.', 'npm-playwright-mcp'), ('Use lazy-tool.', 'lazy-tools'),
            ('Use mlflow-mcp.', 'mlflow'),
        ):
            self.assertIn(expected, selection.select_mcp_servers(config, query, []))
        config['serena']['enabled'] = False
        self.assertNotIn('serena', selection.select_mcp_servers(config, 'Use Serena.', []))

    def test_paper_search_routes_to_arxiv_and_paperswithcode_when_available(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "arxiv", "paperswithcode")}
        selected = selection.select_mcp_servers(config, "Search papers about diffusion models", [])
        self.assertIn("arxiv", selected)
        self.assertIn("paperswithcode", selected)

    def test_capability_discovery_stays_available_for_later_turns(self):
        config = {name: {'enabled': True} for name in (
            'local-file-edit', 'local-repo-context', 'lazy-tools')}
        for query in ('Find available MCP tools', 'Search the tool catalog for a database capability',
                      'Edit this Python file'):
            self.assertIn('lazy-tools', selection.select_mcp_servers(config, query, []))
        config['lazy-tools']['enabled'] = False
        self.assertNotIn('lazy-tools', selection.select_mcp_servers(config, 'Use lazy-tool', []))

    def test_unity_requests_select_unity_mcp_by_query_or_explicit_tag(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "unity-mcp", "unity-mcp-resources")}
        expected = {"unity-mcp", "unity-mcp-resources"}
        self.assertTrue(expected <= selection.select_mcp_servers(
            config, "Create a cube in the Unity Editor", []).keys())
        self.assertFalse(expected & selection.select_mcp_servers(
            config, "unrelated", ["unity-mcp-orchestrator"]).keys())
        self.assertTrue(expected <= selection.select_mcp_servers(
            config, "unrelated", [], {"unitymcp": "1"}).keys())
        self.assertFalse(expected & selection.select_mcp_servers(
            config, "Tune model sampling settings", []).keys())

    def test_blender_skill_selects_only_the_blender_server(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "local-blender", "local-3mf-maker")}
        selected = selection.select_mcp_servers(config, "unrelated", ["blender-mcp"])
        self.assertIn("local-blender", selected)
        self.assertNotIn("local-3mf-maker", selected)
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

    def test_empty_query_and_empty_skills_have_safe_results(self):
        self.assertEqual(selection.rank_skills(SKILLS, "please use it"), ["verification-before-completion"])
        self.assertEqual(selection.rank_skills([], "unique terms"), [])
        self.assertEqual(selection.rank_skills(SKILLS, "dataset validation", limit=0)[0], "dataset-validation")

    def test_mcp_selection_keeps_core_tools_and_adds_only_relevant_browser(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "local-memory", "local-web-search",
            "local-filesystem", "context7", "lazy-tools", "npm-playwright-mcp",
            "npm-browsermcp-mcp", "serena", "ssh-hosts")}
        result = selection.select_mcp_servers(
            config, "Check the frontend browser rendering at a narrow viewport",
            ["frontend-visual-testing"],
        )
        self.assertEqual(set(result), {"local-file-edit", "local-repo-context", "lazy-tools", "npm-playwright-mcp"})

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

    def test_filesystem_ssh_and_browser_extension_requests_select_their_mcps(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "local-filesystem",
            "ssh-hosts", "npm-browsermcp-mcp", "npm-playwright-mcp",
        )}
        self.assertIn("local-filesystem", selection.select_mcp_servers(
            config, "List the files in this directory", []))
        self.assertIn("ssh-hosts", selection.select_mcp_servers(
            config, "SSH into my Jetson host", []))
        browser = selection.select_mcp_servers(config, "Connect to the browser extension", [])
        self.assertIn("npm-browsermcp-mcp", browser)

    def test_mcp_selection_routes_each_specialized_request_and_respects_server_state(self):
        names = (
            "local-file-edit", "local-repo-context", "local-memory", "local-web-search",
            "local-filesystem", "context7", "lazy-tools", "npm-playwright-mcp",
            "npm-browsermcp-mcp", "serena", "github", "mlflow", "arxiv", "sequential-thinking",
            "sentry", "npm-wonderwhy-er-desktop-commander", "postgres", "database", "ssh-hosts",
            "local-blender", "upstream-blender", "local-3mf-maker", "unity-mcp", "unity-mcp-resources",
        )
        config = {name: {"enabled": True} for name in names}
        cases = (
            ("Remember this checkpoint", [], {}, {"local-memory"}),
            ("Search the latest sources online", [], {}, {"local-web-search"}),
            ("Use Context7", [], {}, {"context7"}),
            ("List files in this directory", [], {}, {"local-filesystem"}),
            ("Think through a complex migration and revise the plan step by step", [], {}, {"sequential-thinking"}),
            ("What is the weather today", [], {}, set()),
            ("Find available MCP tools", [], {}, {"lazy-tools"}),
            ("Take a browser screenshot", [], {}, {"npm-playwright-mcp"}),
            ("Run tests against the Unity WebGL game", [], {}, {"npm-playwright-mcp"}),
            ("Connect to the browser extension", [], {}, {"npm-browsermcp-mcp"}),
            ("SSH into the Jetson host", [], {}, {"ssh-hosts"}),
            ("Use Serena", [], {}, {"serena"}),
            ("Create a scene in Unity", [], {}, {"unity-mcp", "unity-mcp-resources"}),
            ("Inspect github workflows", [], {}, {"github"}),
            ("Check mlflow", [], {}, {"mlflow"}),
            ("Search arxiv papers", [], {}, {"arxiv"}),
            ("Inspect sentry", [], {}, {"sentry"}),
            ("Use desktop commander", [], {}, {"npm-wonderwhy-er-desktop-commander"}),
            ("Improve the Porsche 3D model in Blender and export a colored 3MF for the slicer", [], {},
             {"local-blender", "local-3mf-maker"}),
            ("Rebuild the porche 911 body and fix its automotive proportions", [], {},
             {"local-blender", "local-3mf-maker"}),
            ("Design a small car model", [], {},
             {"local-blender", "local-3mf-maker"}),
            ("Build a multi-part mechanical CAD assembly", [], {},
             {"local-blender", "local-3mf-maker"}),
            ("Inspect the active Blender addon status and live viewport", [], {},
             {"local-blender", "local-3mf-maker"}),
            ("Query postgres schema", [], {}, {"postgres", "database"}),
            ("Anything", [], {"browserextension": "1", "sshhost": "host"}, {"npm-browsermcp-mcp", "ssh-hosts"}),
        )
        for query, skills, tags, expected in cases:
            result = selection.select_mcp_servers(config, query, skills, tags)
            self.assertTrue(expected <= result.keys(), (query, result))
        config["local-memory"] = SimpleNamespace(enabled=False)
        result = selection.select_mcp_servers(config, "Remember a checkpoint", [])
        self.assertNotIn("local-memory", result)
        unrelated = selection.select_mcp_servers(config, "Tune Qwen model sampling parameters", [])
        self.assertNotIn("local-blender", unrelated)
        self.assertNotIn("upstream-blender", unrelated)
        self.assertNotIn("local-3mf-maker", unrelated)

    def test_skill_and_tag_routes_can_select_memory_docs_and_browser_extension(self):
        config = {name: {"enabled": True} for name in (
            "local-file-edit", "local-repo-context", "local-memory", "local-web-search",
            "context7", "npm-playwright-mcp", "npm-browsermcp-mcp", "github", "serena",
        )}
        memory = selection.select_mcp_servers(config, "unrelated", [], {"usememory": "1"})
        self.assertIn("local-memory", memory)
        research = selection.select_mcp_servers(config, "", ["technical-research"])
        self.assertIn("local-web-search", research)
        docs = selection.select_mcp_servers(config, "current package documentation", [])
        self.assertIn("context7", docs)
        extension = selection.select_mcp_servers(config, "", [], {"browserextension": "1"})
        self.assertIn("npm-browsermcp-mcp", extension)


if __name__ == "__main__":
    unittest.main()
