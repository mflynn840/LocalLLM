import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare-openwebui-router.py"
SPEC = importlib.util.spec_from_file_location("prepare_openwebui_router", SCRIPT)
ROUTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ROUTER)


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
        self.assertEqual(selector["contexts"], [4096, 8192, 16384, 32768, 65536, 100000])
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

    def test_custom_ceiling_is_included_without_larger_windows(self):
        self.assertEqual(ROUTER.context_sizes(50000), [4096, 8192, 16384, 32768, 50000])


if __name__ == "__main__":
    unittest.main()
