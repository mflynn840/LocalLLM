import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tests.support import load_repo_module


ROUTER = load_repo_module(
    "prepare_openwebui_router", "scripts", "models", "prepare-openwebui-router.py"
)


class OpenWebUIRouterConfigTests(unittest.TestCase):
    def test_catalog_models_route_to_queue_and_startup_model_uses_selected_quant(self):
        config = ROUTER.generate_config(100000, "qwen3-coder-30b-a3b", "Q5_K_M")

        self.assertIn("model_name: local-model", config)
        self.assertIn("model_name: qwen3-coder-30b-a3b", config)
        self.assertIn("model: openai/openhands-qwen3-coder-30b-a3b-qQ5_K_M-ctx100000", config)
        self.assertIn("api_base: os.environ/OPENWEBUI_QUEUE_API_BASE", config)
        self.assertIn("model: openai/openhands-gemma-4-12b-qQ4_K_M-ctx100000", config)

    def test_rejects_unknown_default_quant(self):
        with self.assertRaisesRegex(ValueError, "Unsupported quantization"):
            ROUTER.generate_config(100000, "qwen3-coder-30b-a3b", "NO_SUCH_QUANT")

    def test_selector_exposes_contexts_and_keeps_the_selected_quant(self):
        alias = "deepseek-v4-pro-qwen3.5-9b-heretic"
        config = ROUTER.generate_config(100000, alias, "Q4_K_M")
        selector = ROUTER.selector_config(100000, alias)
        self.assertEqual(
            selector["contexts"],
            [4096, 8192, 16384, 32768, 49152, 65536, 81920, 98304, 100000],
        )
        self.assertIn(alias, selector["models"])
        self.assertIn(f"model: openai/openhands-{alias}-qQ4_K_M-ctx100000\n", config)
        self.assertNotIn("model_name: webui-", config)

    def test_fixed_backend_only_exposes_its_configured_window(self):
        alias = "qwen3.8-flash-next"
        config = ROUTER.generate_config(50000, alias, "IQ3_XXS", single_model=True)
        selector = ROUTER.selector_config(50000, alias, single_model=True)
        self.assertEqual(selector["contexts"], [50000])
        self.assertEqual(list(selector["models"]), [alias])
        self.assertNotIn("model_name: webui-", config)

    def test_openrouter_catalog_exposes_every_provider_model(self):
        config = ROUTER.generate_config(
            8192,
            "anthropic/claude-sonnet-4",
            "",
            openrouter_models=["anthropic/claude-sonnet-4", "openai/gpt-4.1-mini"],
        )
        self.assertIn("model_name: local-model", config)
        self.assertIn("model_name: anthropic/claude-sonnet-4", config)
        self.assertIn("model_name: openai/gpt-4.1-mini", config)
        self.assertIn("model: openrouter/openai/gpt-4.1-mini", config)
        self.assertIn("api_key: os.environ/OPENROUTER_API_KEY", config)

    def test_custom_ceiling_is_included_without_larger_windows(self):
        self.assertEqual(ROUTER.context_sizes(50000), [4096, 8192, 16384, 32768, 49152, 50000])

    def test_250k_ceiling_has_intermediate_context_choices(self):
        contexts = ROUTER.context_sizes(250000)
        self.assertEqual(contexts[-1], 250000)
        self.assertIn(163840, contexts)
        self.assertIn(196608, contexts)
        self.assertIn(200000, contexts)
        self.assertIn(245760, contexts)

    def test_catalog_validation_rejects_bad_rows_aliases_and_empty_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "config/models.tsv"
            catalog.parent.mkdir()
            with patch.object(ROUTER, "ROOT", root):
                catalog.write_text("bad|row\n")
                with self.assertRaisesRegex(ValueError, "Invalid model catalog row"):
                    ROUTER.read_catalog()
                catalog.write_text("bad alias|Demo|repo|folder|Q4_K_M\n")
                with self.assertRaisesRegex(ValueError, "Invalid model alias"):
                    ROUTER.read_catalog()
                catalog.write_text("# comments only\n\n")
                with self.assertRaisesRegex(ValueError, "catalog is empty"):
                    ROUTER.read_catalog()

    def test_generation_rejects_context_and_invalid_quant_and_uses_default_quant(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "config/models.tsv"
            catalog.parent.mkdir()
            catalog.write_text("demo|Demo|owner/model|demo|Q4_K_M|Q4_K_M,Q5_K_M\n")
            with patch.object(ROUTER, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "at least 4096"):
                    ROUTER.generate_config(2048, "demo", "Q4_K_M")
                with self.assertRaisesRegex(ValueError, "Unknown default model"):
                    ROUTER.generate_config(4096, "unknown", "Q4_K_M")
                with self.assertRaisesRegex(ValueError, "Invalid default quantization"):
                    ROUTER.generate_config(4096, "demo", "bad quant")
                self.assertIn("qQ4_K_M", ROUTER.generate_config(4096, "demo", ""))

    def test_cli_writes_config_and_optional_selector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "config/models.tsv"
            catalog.parent.mkdir()
            catalog.write_text("demo|Demo|owner/model|demo|Q4_K_M\n")
            output = root / "out/router.yaml"
            selector = root / "out/selector.json"
            argv = [
                "prepare-openwebui-router.py", "--context", "8192", "--default-model", "demo",
                "--output", str(output), "--selector-output", str(selector),
            ]
            with patch.object(ROUTER, "ROOT", root), patch.object(sys, "argv", argv):
                ROUTER.main()
            self.assertIn("model_name: demo", output.read_text())
            self.assertEqual(json.loads(selector.read_text())["contexts"], [4096, 8192])

            entrypoint_argv = [
                "prepare-openwebui-router.py", "--context", "8192", "--default-model",
                "qwen3-coder-30b-a3b", "--output", str(output),
            ]
            with patch.object(sys, "argv", entrypoint_argv):
                import runpy
                runpy.run_path(str(ROUTER.__file__), run_name="__main__")


if __name__ == "__main__":
    unittest.main()
