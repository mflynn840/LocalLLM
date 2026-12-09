"""Launch-time and live context synchronization against the installed OpenHands SDK."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    from openhands.agent_server.local_execution import apply_llm_limits, apply_model_selection
    from openhands.sdk import LLM
    from openhands.sdk.context.condenser import LLMSummarizingCondenser
    from openhands.sdk.context.agent_context import AgentContext
    from openhands.sdk.conversation.impl.local_conversation import LocalConversation
    from openhands.sdk.launch import ResolvedLaunch
    from openhands.sdk.mcp import MCPServer
    from openhands.sdk.settings.model import (
        LLMSummarizingCondenserSettings,
        NoOpCondenserSettings,
        OpenHandsAgentSettings,
    )
except ImportError:
    apply_llm_limits = apply_model_selection = LLM = None
    AgentContext = LLMSummarizingCondenser = LocalConversation = MCPServer = ResolvedLaunch = None
    LLMSummarizingCondenserSettings = NoOpCondenserSettings = OpenHandsAgentSettings = None


@unittest.skipIf(LLM is None, "Requires the native OpenHands SDK environment")
class OpenHandsModelLaunchTests(unittest.TestCase):
    def request(self, context: int = 196608, text: str = ""):
        return SimpleNamespace(
            tags={
                "localmodel": "qwen4-35b-a3b-heretic",
                "localquant": "Q4_K_M",
                "localcontext": str(context),
                "localeffort": "high",
            },
            initial_message=SimpleNamespace(content=[SimpleNamespace(text=text)] if text else []),
        )

    def test_3d_profile_enables_blender_tools_and_inline_mcp_workflow(self):
        mcp = {
            name: MCPServer(transport="stdio", command="/bin/true")
            for name in ("local-file-edit", "local-repo-context", "local-blender",
                         "upstream-blender", "local-3mf-maker", "local-orcaslicer")
        }
        settings = OpenHandsAgentSettings(
            llm=LLM(model="litellm_proxy/local-model"),
            agent_context=AgentContext(system_message_suffix="<3d-design-studio-workflow>"),
            mcp_config=mcp,
        )

        source = apply_llm_limits(
            ResolvedLaunch(settings=settings),
            self.request(text="Rebuild the car body and improve its proportions."),
        )

        self.assertEqual(set(source.settings.mcp_config), {
            "local-file-edit", "local-repo-context", "local-blender", "local-3mf-maker",
        })
        suffix = source.settings.agent_context.system_message_suffix
        self.assertIn("<blender-mcp-workflow>", suffix)
        self.assertIn("requires Blender Python source directly in its `script` argument", suffix)
        self.assertIn("do not author modeling scripts through terminal", suffix)

    def test_launch_config_builds_context_matched_summary_condenser(self):
        settings = OpenHandsAgentSettings(
            llm=LLM(model="litellm_proxy/local-model", max_input_tokens=500000),
            condenser=LLMSummarizingCondenserSettings(),
        )
        source = ResolvedLaunch(settings=settings)
        with patch.dict(os.environ, {
            "OPENHANDS_MODEL_CATALOG_PATH": "/opt/local-models/models.tsv",
            "CONTEXT_SIZE": "1000000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "1000000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
            "OPENHANDS_LLM_TIMEOUT": "500",
            "LLM_BASE_URL": "http://openhands-llm-gateway:4000/v1",
            "LLM_API_KEY": "test-key",
        }):
            source = apply_llm_limits(source, self.request())
            source = apply_model_selection(source, self.request())

        llm = source.settings.llm
        condenser_settings = source.settings.condenser
        self.assertEqual(llm.max_input_tokens, 192512)
        self.assertEqual(llm.max_output_tokens, 4096)
        self.assertEqual(llm.reasoning_effort, "high")
        self.assertEqual(llm.temperature, 0.4)
        self.assertEqual(llm.top_p, 0.95)
        self.assertEqual(llm.top_k, 20)
        self.assertEqual(llm.litellm_extra_body["presence_penalty"], 0.3)
        self.assertTrue(llm.capability_overrides["supports_vision"])
        self.assertEqual(condenser_settings.max_tokens, 154009)
        self.assertFalse(hasattr(condenser_settings, "llm"))

        condenser = condenser_settings.build_condenser(llm)
        self.assertIsInstance(condenser, LLMSummarizingCondenser)
        self.assertEqual(condenser.llm.model, llm.model)
        self.assertEqual(condenser.llm.max_input_tokens, llm.max_input_tokens)
        self.assertFalse(condenser.llm.stream)

    def test_default_local_qwen_profile_gets_tuned_q6_settings_without_picker_tags(self):
        settings = OpenHandsAgentSettings(
            llm=LLM(model="litellm_proxy/local-model", reasoning_effort="high")
        )
        request = SimpleNamespace(tags={}, initial_message=SimpleNamespace(content=[]))
        with patch.dict(os.environ, {
            "OPENHANDS_MODEL_CATALOG_PATH": str(Path(__file__).resolve().parents[2] / "config/models.tsv"),
            "LLM_MODEL": "litellm_proxy/local-model",
            "OPENHANDS_DEFAULT_MODEL_ALIAS": "qwen4-35b-a3b-heretic",
            "MODEL_QUEUE_BACKEND_QUANT": "Q6_K",
            "OPENHANDS_DEFAULT_CONTEXT": "200000",
            "CONTEXT_SIZE": "250000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "250000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
            "OPENHANDS_LLM_TIMEOUT": "500",
            "LLM_BASE_URL": "http://openhands-llm-gateway:4000/v1",
            "LLM_API_KEY": "test-key",
        }):
            launch = apply_model_selection(ResolvedLaunch(settings=settings), request)

        llm = launch.settings.llm
        self.assertEqual(
            llm.model,
            "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ6_K-ctx200000",
        )
        self.assertEqual(llm.max_input_tokens, 195904)
        self.assertEqual(llm.max_output_tokens, 4096)
        self.assertEqual(llm.temperature, 0.4)
        self.assertEqual(llm.top_p, 0.95)
        self.assertEqual(llm.top_k, 20)
        self.assertEqual(llm.litellm_extra_body["presence_penalty"], 0.3)
        self.assertEqual(llm.reasoning_effort, "medium")

    def test_input_token_budget_from_parent_normalizes_to_total_context_window(self):
        settings = OpenHandsAgentSettings(llm=LLM(model="litellm_proxy/local-model"))
        source = ResolvedLaunch(settings=settings)
        request = self.request(context=245904)
        with patch.dict(os.environ, {
            "OPENHANDS_MODEL_CATALOG_PATH": "/opt/local-models/models.tsv",
            "CONTEXT_SIZE": "1000000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "1000000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
            "OPENHANDS_LLM_TIMEOUT": "500",
            "OPENHANDS_OUTPUT_RESERVE_TOKENS": "4096",
            "LLM_BASE_URL": "http://openhands-llm-gateway:4000/v1",
            "LLM_API_KEY": "test-key",
        }):
            source = apply_model_selection(source, request)

        self.assertEqual(
            source.settings.llm.model,
            "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx250000",
        )
        self.assertEqual(source.settings.llm.max_input_tokens, 245904)

    def test_unavailable_context_error_reports_selection_and_model_limit(self):
        settings = OpenHandsAgentSettings(llm=LLM(model="litellm_proxy/local-model"))
        with patch.dict(os.environ, {
            "OPENHANDS_MODEL_CATALOG_PATH": "/opt/local-models/models.tsv",
            "CONTEXT_SIZE": "1000000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "1000000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
        }), self.assertRaisesRegex(Exception, "245,905.*250,000"):
            apply_model_selection(ResolvedLaunch(settings=settings), self.request(context=245905))

    def test_active_switch_updates_old_context_variant_and_keeps_separate_condensers(self):
        old_llm = LLM(
            model="litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx32768",
            max_input_tokens=32768,
            api_key="active-qwen-key",
            capability_overrides={"supports_vision": True, "supports_reasoning_effort": True},
            reasoning_effort="high",
        )
        condenser = LLMSummarizingCondenser(
            llm=old_llm.model_copy(update={
                "usage_id": "condenser", "stream": False, "api_key": None,
            }),
            max_tokens=26214,
        )
        current = SimpleNamespace(agent=SimpleNamespace(condenser=condenser))
        new_llm = old_llm.model_copy(update={
            "model": "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx196608",
            "max_input_tokens": 196608,
            "api_key": "active-qwen-key",
        })

        switched = LocalConversation._condenser_for_switched_llm(current, old_llm, new_llm)
        self.assertEqual(switched.llm.model, new_llm.model)
        self.assertEqual(switched.llm.max_input_tokens, 196608)
        self.assertEqual(switched.llm.api_key.get_secret_value(), "active-qwen-key")
        self.assertFalse(switched.llm.stream)
        self.assertEqual(switched.max_tokens, 157286)

        separate = condenser.model_copy(update={
            "llm": condenser.llm.model_copy(update={"model": "litellm_proxy/separate-summarizer"}),
        })
        current.agent.condenser = separate
        unchanged = LocalConversation._condenser_for_switched_llm(current, old_llm, new_llm)
        self.assertEqual(unchanged.llm.model, "litellm_proxy/separate-summarizer")

    def test_noop_condenser_settings_are_preserved(self):
        settings = OpenHandsAgentSettings(
            llm=LLM(model="litellm_proxy/local-model", max_input_tokens=500000),
            condenser=NoOpCondenserSettings(),
        )
        with patch.dict(os.environ, {
            "OPENHANDS_MODEL_CATALOG_PATH": "/opt/local-models/models.tsv",
            "CONTEXT_SIZE": "1000000",
            "OPENHANDS_MODEL_CONTEXT_MAX": "1000000",
            "OPENHANDS_QWEN4_CONTEXT_MAX": "250000",
            "OPENHANDS_LLM_TIMEOUT": "500",
            "LLM_BASE_URL": "http://openhands-llm-gateway:4000/v1",
            "LLM_API_KEY": "test-key",
        }):
            source = apply_llm_limits(ResolvedLaunch(settings=settings), self.request())
            source = apply_model_selection(source, self.request())
        self.assertEqual(source.settings.condenser.condenser_kind, "no_op")
        self.assertFalse(hasattr(source.settings.condenser, "max_tokens"))


if __name__ == "__main__":
    unittest.main()
