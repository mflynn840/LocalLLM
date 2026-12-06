"""Version-checked, idempotent patches for the Canvas launch boundary."""
WRAPPER = '''
def launch_source(request, stores, cipher):
    from .local_execution import apply_launch_overrides
    return apply_launch_overrides(_launch_source(request, stores, cipher), request)

'''


def patch_launch_source(source):
    if 'from .local_execution import apply_launch_overrides' in source:
        return source
    if 'from .local_execution import apply_terminal_mode' in source:
        return source.replace('from .local_execution import apply_terminal_mode',
                              'from .local_execution import apply_launch_overrides').replace(
                                  'return apply_terminal_mode(', 'return apply_launch_overrides(')
    if 'def launch_source(' not in source or '\ndef request_secrets(' not in source or 'def _launch_source(' in source:
        raise ValueError('Unsupported OpenHands launch.py layout')
    source = source.replace('def launch_source(', 'def _launch_source(', 1)
    return source.replace('\ndef request_secrets(', '\n' + WRAPPER + 'def request_secrets(', 1)


def patch_entrypoint(source):
    # The stock executable is frozen and ignores changes to site-packages.
    # Run the installed, version-pinned Python server that the hook patches.
    before = '  openhands-agent-server --port "$AGENT_SERVER_PORT"'
    after = '  python -m openhands.agent_server --port "$AGENT_SERVER_PORT"'
    if after in source:
        return source
    if source.count(before) != 1:
        raise ValueError('Unsupported Canvas agent-server entrypoint layout')
    return source.replace(before, after, 1)


def patch_condenser_context_switch(source):
    """Keep a same-model summary condenser in sync when a conversation changes context.

    OpenHands gives its summarizing condenser ``stream=False`` and can leave
    it on an older context variant after a prior ``switch_llm``. The SDK's
    default full-config equality check then treats it as a different model.
    Match the same model/config while ignoring context and streaming, retain
    the condenser's non-streaming behavior, and leave a genuinely separate
    condenser model untouched.
    """
    marker = "    def _condenser_for_switched_llm("
    next_method = "\n    def _reject_llm_switch_on_acp("
    if "# LocalLLM: sync same-model condenser context" in source:
        return source
    start = source.find(marker)
    end = source.find(next_method, start + len(marker)) if start >= 0 else -1
    if start < 0 or end < 0:
        raise ValueError("Unsupported OpenHands LocalConversation condenser switch layout")
    replacement = '''    def _condenser_for_switched_llm(
        self,
        current_llm: LLM,
        new_llm: LLM,
    ) -> CondenserBase | None:
        condenser = self.agent.condenser
        if not isinstance(condenser, LLMSummarizingCondenser):
            return condenser

        current_config = current_llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id", "stream", "max_input_tokens"},
        )
        condenser_config = condenser.llm.model_dump(
            mode="json",
            context=client_context("plaintext"),
            exclude={"usage_id", "stream", "max_input_tokens"},
        )
        current_model = current_config.get("model", "")
        condenser_model = condenser_config.get("model", "")

        def without_context_variant(model: str) -> str:
            prefix, separator, context_size = model.rpartition("-ctx")
            return prefix if separator and context_size.isdigit() else model

        same_model = without_context_variant(current_model) == without_context_variant(condenser_model)
        current_config["model"] = without_context_variant(current_model)
        condenser_config["model"] = without_context_variant(condenser_model)
        if not same_model or condenser_config != current_config:
            return condenser

        # Use the new context/model/credentials/effort, while retaining the
        # condenser's own usage bucket and its intentional non-streaming mode.
        condenser_llm = condenser.llm.model_copy(update={
            **new_llm.model_dump(mode="python", exclude={"usage_id", "stream"}),
            "usage_id": condenser.llm.usage_id,
            "stream": condenser.llm.stream,
        })
        updates = {"llm": condenser_llm}
        if new_llm.max_input_tokens:
            updates["max_tokens"] = int(new_llm.max_input_tokens * 0.8)
        return condenser.model_copy(update=updates)
'''
    replacement = replacement.replace(
        "    def _condenser_for_switched_llm(\n",
        "    # LocalLLM: sync same-model condenser context\n    def _condenser_for_switched_llm(\n",
        1,
    )
    return source[:start] + replacement + source[end:]
