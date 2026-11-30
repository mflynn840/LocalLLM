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


if __name__ == "__main__":
    unittest.main()
