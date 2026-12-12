#!/usr/bin/env python3
"""Install the local execution switch and safe shared-workspace behavior."""
from pathlib import Path
import hashlib
import re
import shutil
from launch_patches import (
    patch_condenser_context_switch,
    patch_entrypoint,
    patch_event_service_mcp_lifecycle,
    patch_unlimited_conversation_iterations,
    patch_conversation_router_workspace_switch,
    patch_launch_source,
    patch_stuck_detector,
    patch_stuck_observation_nudge,
)

SITE = Path("/usr/local/lib/python3.13/site-packages/openhands")
APP = Path("/opt/agent-canvas")
HERE = Path(__file__).parent


def main():
    launch = SITE / "agent_server/launch.py"
    launch.write_text(patch_launch_source(launch.read_text()))
    local_conversation = SITE / "sdk/conversation/impl/local_conversation.py"
    local_conversation.write_text(patch_stuck_observation_nudge(
        patch_condenser_context_switch(local_conversation.read_text())
    ))
    stuck_detector = SITE / "sdk/conversation/stuck_detector.py"
    stuck_detector.write_text(patch_stuck_detector(stuck_detector.read_text()))
    event_service = SITE / "agent_server/event_service.py"
    event_source = patch_event_service_mcp_lifecycle(event_service.read_text())
    event_service.write_text(patch_unlimited_conversation_iterations(event_source))
    conversation_router = SITE / "agent_server/conversation_router.py"
    conversation_router.write_text(
        patch_conversation_router_workspace_switch(conversation_router.read_text())
    )
    shutil.copy2(HERE / "workspace_switch.py", SITE / "agent_server/workspace_switch.py")
    shutil.copy2(HERE / "fuzzy_stuck.py", SITE / "agent_server/fuzzy_stuck.py")
    shutil.copy2(HERE / "qwen_token_count.py", SITE / "agent_server/qwen_token_count.py")
    entrypoint = APP / "entrypoint.sh"
    entrypoint.write_text(patch_entrypoint(entrypoint.read_text()))
    shutil.copy2(HERE / "local_execution.py", SITE / "agent_server/local_execution.py")
    shutil.copy2(HERE / "async_subagents.py", SITE / "agent_server/async_subagents.py")
    shutil.copy2(HERE / "prompt_budget.py", SITE / "agent_server/prompt_budget.py")
    shutil.copy2(HERE / "skill_selection.py", SITE / "agent_server/skill_selection.py")
    shutil.copy2(HERE / "mcp_lifecycle.py", SITE / "agent_server/mcp_lifecycle.py")

    # LiteLLM does not recognize our locally named Qwen4 Heretic route as a
    # vision model. Add it to OpenHands' SDK-owned capability table so older
    # conversations without per-launch capability overrides can still accept
    # images, as well as newly launched conversations.
    model_features = SITE / "sdk/llm/utils/model_features.py"
    source = model_features.read_text()
    capability_anchor = '_MODEL_CAPABILITIES: tuple[tuple[str, dict[str, bool | str]], ...] = (\n'
    old_capability_entry = '    ("*qwen4-35b-a3b-heretic*", {"supports_vision": True}),\n'
    capability_entry = '    ("*qwen4-35b-a3b-heretic*", {"supports_vision": True, "supports_sampling_params": True}),\n'
    if capability_entry not in source:
        if old_capability_entry in source:
            source = source.replace(old_capability_entry, capability_entry, 1)
        elif capability_anchor in source:
            source = source.replace(capability_anchor, capability_anchor + capability_entry, 1)
        else:
            raise SystemExit("Unsupported OpenHands SDK model capability table layout")
        model_features.write_text(source)

    # Some coding agents include a short human-readable label alongside a
    # terminal command. The current TerminalAction schema forbids unknown
    # fields, so that otherwise harmless label causes Pydantic to reject the
    # entire command before it reaches the shell. Accept it explicitly; the
    # terminal executor continues to execute only `command`.
    terminal_definition = SITE / "tools/terminal/definition.py"
    source = terminal_definition.read_text()
    terminal_description = '''    description: str | None = Field(
        default=None,
        description=(
            "Optional short description of the command's purpose. Accepted "
            "for compatibility with agents that include a label; the terminal "
            "executes only the command field. Always send valid JSON with a "
            "string command, including when resetting (use command empty and "
            "reset true). Do not send Python dict syntax or XML tags."
        ),
    )
'''
    terminal_command_anchor = "    command: str = Field(\n"
    if terminal_description not in source:
        if terminal_command_anchor not in source:
            raise SystemExit("Unsupported OpenHands TerminalAction schema layout")
        source = source.replace(
            terminal_command_anchor,
            terminal_description + terminal_command_anchor,
            1,
        )
        terminal_definition.write_text(source)

    # A reset currently drops a configured terminal_type and lets the SDK
    # auto-detect a new backend. In My PC (WSL) mode that silently routes the
    # next command back into the agent container. Keep the selected backend.
    terminal_impl = SITE / "tools/terminal/impl.py"
    source = terminal_impl.read_text()
    reset_default = (
        "            no_change_timeout_seconds=original_no_change_timeout,\n"
        "            terminal_type=None,\n"
        "            shell_path=self.shell_path,\n"
    )
    reset_preserved = (
        "            no_change_timeout_seconds=original_no_change_timeout,\n"
        "            # LocalLLM: preserve the selected execution mode across reset.\n"
        "            terminal_type=self._terminal_type,\n"
        "            shell_path=self.shell_path,\n"
    )
    if reset_default in source:
        source = source.replace(reset_default, reset_preserved, 1)
        terminal_impl.write_text(source)
    elif reset_preserved not in source:
        raise SystemExit("Unsupported OpenHands terminal reset layout")

    # Local models may omit outer JSON braces or append completion chatter to
    # otherwise valid tool arguments. Recover only unambiguous object forms for
    # every tool; terminal polling/reset calls also have safe special handling.
    agent = SITE / "sdk/agent/agent.py"
    source = agent.read_text()
    terminal_args_direct_old = '''            raw_arguments = tool_call.arguments
            if requested_tool_name in {"terminal", "TerminalTool"}:
                arguments, raw_arguments = parse_terminal_tool_arguments(
                    raw_arguments, parse_tool_call_arguments
                )
                if raw_arguments != tool_call.arguments:
                    tool_call = tool_call.model_copy(update={"arguments": raw_arguments})
            else:
                arguments = parse_tool_call_arguments(raw_arguments)
'''
    terminal_args_raw_old = '''            if requested_tool_name in {"terminal", "TerminalTool"}:
                arguments, raw_arguments = parse_terminal_tool_arguments(
                    raw_arguments, parse_tool_call_arguments
                )
                if raw_arguments != tool_call.arguments:
                    tool_call = tool_call.model_copy(update={"arguments": raw_arguments})
            else:
                arguments = parse_tool_call_arguments(raw_arguments)
'''
    terminal_args_direct_patch = '''            raw_arguments = tool_call.arguments
            if requested_tool_name in {"terminal", "TerminalTool"}:
                arguments, raw_arguments = parse_terminal_tool_arguments(
                    raw_arguments, parse_tool_call_arguments
                )
            else:
                arguments, raw_arguments = parse_tool_call_arguments_with_recovery(
                    raw_arguments, parse_tool_call_arguments
                )
            if raw_arguments != tool_call.arguments:
                tool_call = tool_call.model_copy(update={"arguments": raw_arguments})
'''
    terminal_args_raw_patch = '''            if requested_tool_name in {"terminal", "TerminalTool"}:
                arguments, raw_arguments = parse_terminal_tool_arguments(
                    raw_arguments, parse_tool_call_arguments
                )
            else:
                arguments, raw_arguments = parse_tool_call_arguments_with_recovery(
                    raw_arguments, parse_tool_call_arguments
                )
            if raw_arguments != tool_call.arguments:
                tool_call = tool_call.model_copy(update={"arguments": raw_arguments})
'''
    agent_parse_anchor = "            arguments = parse_tool_call_arguments(tool_call.arguments)\n"
    raw_parse_anchor = "            arguments = parse_tool_call_arguments(raw_arguments)\n"
    if (terminal_args_direct_patch not in source and
            terminal_args_raw_patch not in source and
            terminal_args_direct_old not in source and
            terminal_args_raw_old not in source and
            agent_parse_anchor not in source and
            raw_parse_anchor not in source):
        raise SystemExit("Unsupported OpenHands SDK tool-argument parser layout")
    terminal_args_module = agent.parent / "terminal_tool_args.py"
    shutil.copy2(HERE / "terminal_tool_args.py", terminal_args_module)
    generic_args_module = agent.parent / "tool_call_args.py"
    shutil.copy2(HERE / "tool_call_args.py", generic_args_module)
    terminal_args_import = "from .terminal_tool_args import parse_terminal_tool_arguments\n"
    generic_args_import = "from .tool_call_args import parse_tool_call_arguments_with_recovery\n"
    future_import = "from __future__ import annotations\n"
    if terminal_args_import not in source or generic_args_import not in source:
        if future_import not in source:
            raise SystemExit("Unsupported OpenHands SDK agent import layout")
        imports = "".join(
            line for line in (terminal_args_import, generic_args_import)
            if line not in source
        )
        source = source.replace(future_import, future_import + imports, 1)
    if terminal_args_direct_old in source:
        source = source.replace(terminal_args_direct_old, terminal_args_direct_patch, 1)
    elif terminal_args_raw_old in source:
        source = source.replace(terminal_args_raw_old, terminal_args_raw_patch, 1)
    elif agent_parse_anchor in source:
        source = source.replace(agent_parse_anchor, terminal_args_direct_patch, 1)
    elif raw_parse_anchor in source:
        source = source.replace(raw_parse_anchor, terminal_args_raw_patch, 1)
    agent.write_text(source)

    editor = SITE / "tools/file_editor/editor.py"
    source = editor.read_text()
    before = '''            # Preserve the original file's permission bits when it already exists.
            if path.exists():
                os.chmod(tmp_path, os.stat(path).st_mode & 0o7777)
            Path.replace(tmp_path, path)'''
    after = '''            parent_stat = path.parent.stat()
            mode = (os.stat(path).st_mode & 0o7777) if path.exists() else 0o664
            if parent_stat.st_mode & 0o020:
                mode |= 0o060
            try:
                os.chown(tmp_path, parent_stat.st_uid, parent_stat.st_gid)
            except PermissionError:
                pass
            os.chmod(tmp_path, mode)
            Path.replace(tmp_path, path)'''
    if before in source:
        source = source.replace(before, after, 1)
    elif after not in source:
        raise SystemExit("Unsupported OpenHands FileEditor atomic-write layout")
    source = re.sub(
        r'(if command == "create" and path\.exists\(\):\s+if path\.is_dir\(\):\s+raise EditorToolParameterInvalidError\(\s+"path",\s+str\(path\),\s+)(f"Path is an existing directory:[^\n]+)',
        r'\1f"Path is an existing directory: {path}. `create` only creates files. Use create_directory or mkdir -p, then create a file inside it.",',
        source,
        count=1,
    )
    editor.write_text(source)

    # OpenHands' own SDK strips its standard session keys before launching shell
    # commands. Extend that allowlist for credentials injected by this Compose app.
    env_helpers = SITE / "sdk/utils/command.py"
    source = env_helpers.read_text()
    anchor = '        "SESSION_API_KEY",\n'
    if anchor not in source:
        raise SystemExit("Unsupported OpenHands sanitized environment layout")
    for key in (
        "LLM_API_KEY", "LOCAL_BACKEND_API_KEY", "VITE_POSTHOG_API_KEY",
        "LITELLM_MASTER_KEY", "LLAMA_API_KEY", "OPENAI_API_KEY",
        "WEB_LOADER_API_KEY", "SEARXNG_SECRET", "WEBUI_SECRET_KEY",
        "WEBUI_ADMIN_PASSWORD",
        "OPENHANDS_GITHUB_TOKEN", "OPENHANDS_SENTRY_TOKEN", "OPENHANDS_POSTGRES_URI",
        "GITHUB_TOKEN", "GH_TOKEN", "SENTRY_AUTH_TOKEN", "SENTRY_ACCESS_TOKEN",
    ):
        entry = f'        "{key}",\n'
        if entry not in source:
            source = source.replace(anchor, anchor + entry, 1)
    env_helpers.write_text(source)

    frontend = APP / "frontend"
    shutil.copy2(HERE / "frontend/local-execution-mode.js", frontend / "local-execution-mode.js")
    shutil.copy2(HERE / "frontend/local-execution-mode.css", frontend / "local-execution-mode.css")
    shutil.copy2(HERE / "frontend/local-model-selector.js", frontend / "local-model-selector.js")
    shutil.copy2(HERE / "frontend/task-resume.js", frontend / "task-resume.js")
    index = frontend / "index.html"
    html = index.read_text()
    original_html = html
    css = '<link rel="stylesheet" href="/canvas/local-execution-mode.css">'
    js = '<script defer src="/canvas/local-execution-mode.js"></script>'
    model_source = HERE / "frontend/local-model-selector.js"
    model_version = hashlib.sha256(model_source.read_bytes()).hexdigest()[:12]
    model_js = f'<script defer src="/canvas/local-model-selector.js?v={model_version}"></script>'
    resume_js = '<script defer src="/canvas/task-resume.js"></script>'
    html = re.sub(
        r'<script defer src="/canvas/local-model-selector\.js(?:\?[^\"]*)?"></script>',
        model_js,
        html,
    )
    if "local-execution-mode.js" not in html:
        html = html.replace("</head>", css + js + model_js + resume_js + "</head>", 1)
    elif "local-model-selector.js" not in html:
        html = html.replace("</head>", model_js + resume_js + "</head>", 1)
    elif "task-resume.js" not in html:
        html = html.replace("</head>", resume_js + "</head>", 1)
    if html != original_html:
        index.write_text(html)
    print("Installed OpenHands execution/workspace selectors and shared-file fixes.")


if __name__ == "__main__":  # pragma: no cover -- importing is the safe, fully tested entry point.
    main()
