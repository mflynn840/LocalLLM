"""Local, terminal-only entry point for the pinned OpenHands SDK."""
import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import dotenv_values
from openhands.sdk import Agent, AgentContext, Conversation, LLM, Tool
from openhands.sdk.skills import Skill
from openhands.sdk.mcp import MCPServer
from pydantic import ValidationError
from openhands.tools.preset.default import get_default_condenser, get_default_tools, register_builtins_agents
from openhands.tools.apply_patch import ApplyPatchTool
from openhands.tools.glob import GlobTool
from openhands.tools.grep import GrepTool

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "config/openhands-skills"
sys.path.insert(0, str(ROOT / "services/openhands"))
from openhands_runtime import EvidenceJournal, RepairBudget, atomic_json, session_lock
from skill_selection import rank_skills


def load_mcp_config(path):
    """Load SDK-native MCP server definitions, without printing credentials."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not all(isinstance(k, str) and k for k in data):
            raise ValueError("expected an object mapping nonempty server IDs to definitions")
        return {name: MCPServer.model_validate(server) for name, server in data.items()}
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        # Pydantic validation errors may echo input values, including secrets.
        raise ValueError(f"Invalid MCP configuration in {path}; check JSON and SDK server fields.") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--resume", type=UUID)
    parser.add_argument("--model", default=os.getenv("OH_MODEL", "local-model"))
    parser.add_argument("--url", default=os.getenv("OH_BASE_URL"))
    parser.add_argument("--skill", action="append", choices=sorted(p.name for p in BUNDLE.iterdir() if (p / "SKILL.md").is_file()))
    parser.add_argument("--all-skills", action="store_true", help="Expose the whole skill catalog instead of request-selected metadata")
    parser.add_argument("--list-skills", action="store_true")
    parser.add_argument("--delegation", action="store_true")
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--mcp-config", type=Path, help="JSON mapping of server IDs to OpenHands SDK MCP server definitions")
    parser.add_argument("--max-iterations", type=int, default=48)
    parser.add_argument("--context-size", type=int, default=32768, help="Total context budget; backend must support it")
    parser.add_argument("--max-output-tokens", type=int)
    parser.add_argument("--state-dir", type=Path, default=Path.home() / ".local/state/localllm-openhands")
    parser.add_argument("--condense", action="store_true", help="Force SDK history condensation before continuing a resumed session")
    parser.add_argument("--artifact", help="Read a saved observation by SHA256; requires --resume")
    parser.add_argument("--start-line", type=int, default=1)
    parser.add_argument("--lines", type=int, default=100)
    args = parser.parse_args()
    if args.max_output_tokens is None:
        args.max_output_tokens = 1024 if args.context_size < 16384 else 2048
    if args.list_skills:
        for path in sorted(BUNDLE.glob("*/SKILL.md")):
            skill = Skill.load(path)
            print(f"{skill.name}\t{skill.description}")
        return
    if not args.task and not args.resume:
        parser.error("Supply a task or --resume SESSION_ID.")
    if args.max_iterations < 1 or args.context_size < 8192 or not 256 <= args.max_output_tokens <= args.context_size // 2:
        parser.error("Use positive iterations, context >=8192 and output between 256 and half the context.")
    if args.context_size - args.max_output_tokens < 16384:
        os.environ["ALLOW_SHORT_CONTEXT_WINDOWS"] = "true"
    state = args.state_dir.resolve()
    session_id = args.resume or uuid4()
    metadata_path = state / session_id.hex / "local-session.json"
    contract_path = state / session_id.hex / "task-contract.json"
    if args.resume and not (state / args.resume.hex).is_dir():
        parser.error("Unknown session ID in local state.")
    previous = json.loads(metadata_path.read_text()) if args.resume and metadata_path.exists() else {}
    contract = json.loads(contract_path.read_text()) if args.resume and contract_path.exists() else {"initial_task": None if args.resume else args.task}
    if args.artifact:
        if not args.resume:
            parser.error("--artifact requires --resume")
        try:
            print(EvidenceJournal(state / session_id.hex).read(args.artifact, args.start_line, args.lines), end="")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        return
    if previous and str(args.workspace.resolve()) != previous["workspace"]:
        parser.error("Resume with the original --workspace to preserve task state.")
    args.browser = args.browser or previous.get("browser", False)
    args.delegation = args.delegation or previous.get("delegation", False)
    try:
        mcp_config = load_mcp_config(args.mcp_config) if args.mcp_config else {}
    except ValueError as exc:
        parser.error(str(exc))
    if previous and previous.get("mcp_servers", []) != sorted(mcp_config):
        parser.error("Resume with the original --mcp-config so tools remain available.")
    config = dotenv_values(ROOT / ".env", interpolate=False)
    url = args.url or f"http://127.0.0.1:{config.get('LITELLM_PORT', '4000')}/v1"
    key = os.getenv("OH_API_KEY")
    if not args.url:
        key = key or config.get("LITELLM_MASTER_KEY")
    model = LLM(model="openai/" + args.model, base_url=url, api_key=key or "local",
                native_tool_calling=True, num_retries=2, timeout=500,
                max_input_tokens=args.context_size - args.max_output_tokens,
                max_output_tokens=args.max_output_tokens)
    # The SDK exposes only names and descriptions until invoke_skill is used.
    # Select a small catalog; the full bundle remains available on disk.
    catalog = [Skill.load(path) for path in sorted(BUNDLE.glob("*/SKILL.md"))]
    selected = rank_skills([{"name": s.name, "description": s.description, "content": s.content} for s in catalog], args.task or "", limit=4)
    skill_names = args.skill or previous.get("skills") or ([s.name for s in catalog] if args.all_skills else selected)
    skills = [Skill.load(BUNDLE / name / "SKILL.md") for name in skill_names]
    context = AgentContext(skills=skills, load_project_skills=True,
                           system_message_suffix=f"Engineering skills are available under {BUNDLE}. Invoke selected skills on demand; the rest remain available on disk. SDK Python is {sys.executable}; the system python/python3 may be absent or a different version. Respect the project's required interpreter. Run {ROOT}/scripts/openhands-inspect --help for inspection. Use {ROOT}/scripts/openhands-exec -- COMMAND for large output or reproducible execution receipts; full output survives resumption. Session observation artifacts are in {state / session_id.hex / 'artifacts'}. Run each required check once and finish after successful verification; repeat only after a relevant change or failure.")
    tools = get_default_tools(enable_browser=args.browser, enable_sub_agents=args.delegation)
    if args.context_size >= 16384:
        tools.extend(Tool(name=t.name) for t in (ApplyPatchTool, GlobTool, GrepTool))
    if args.delegation:
        register_builtins_agents(enable_browser=args.browser)
        from openhands.sdk.subagent import (
            agent_definition_to_factory,
            load_agents_from_dir,
            register_agent_if_absent,
        )

        for definition in load_agents_from_dir(ROOT / "config" / "openhands-agents"):
            register_agent_if_absent(
                name=definition.name,
                factory_func=agent_definition_to_factory(definition),
                description=definition,
            )
    # Fixed prompt/schema overhead can already exceed 80% of an 8K input
    # budget. Condensing that fixed prefix cannot make it smaller.
    fraction = .95 if args.context_size < 16384 else .8
    condenser = get_default_condenser(model).model_copy(update={"max_tokens": int(model.max_input_tokens * fraction)})
    agent = Agent(llm=model, tools=tools, mcp_config=mcp_config,
                  agent_context=context, condenser=condenser)
    with session_lock(state, session_id):
        journal = EvidenceJournal(state / session_id.hex, secrets=[key])
        repairs = RepairBudget()
        metadata = {"workspace": str(args.workspace.resolve(strict=True)), "skills": skill_names,
                    "model": args.model, "context_size": args.context_size,
                    "output_reserve": args.max_output_tokens, "mcp_servers": sorted(mcp_config),
                    "browser": args.browser, "delegation": args.delegation}
        conversation = Conversation(agent, workspace=metadata["workspace"],
                                    persistence_dir=str(state), conversation_id=session_id,
                                    callbacks=[journal, repairs], max_iteration_per_run=args.max_iterations)
        repairs.pause = conversation.pause
        atomic_json(metadata_path, metadata)
        contract.update(workspace=metadata["workspace"],
                        previous_instruction=contract.get("last_instruction"),
                        last_instruction=args.task or contract.get("last_instruction"))
        atomic_json(contract_path, contract)
        print(f"Session {session_id}", flush=True)
        started = time.monotonic()
        old_handlers = {}
        def pause(signum, frame):
            conversation.pause()
        for signum in (signal.SIGINT, signal.SIGTERM):
            old_handlers[signum] = signal.signal(signum, pause)
        try:
            if args.resume:
                conversation.send_message(f"Before resuming edits, read the durable task contract at {contract_path}. It preserves the original task and latest instructions independently of history summaries. The newest user instruction takes precedence.")
            if args.task:
                conversation.send_message(args.task)
            if args.condense:
                conversation.condense()
            conversation.run()
        finally:
            metadata.update(seconds=round(time.monotonic() - started, 3),
                            status=str(conversation.state.execution_status),
                            stats=conversation.conversation_stats.model_dump(mode="json"),
                            events=journal.counts, repair_budget_exhausted=repairs.exhausted)
            atomic_json(metadata_path, metadata)
            conversation.close()
            for signum, handler in old_handlers.items():
                signal.signal(signum, handler)
        if repairs.exhausted:
            print("Paused after three consecutive tool errors. Review session evidence and resume with a correction.", file=sys.stderr)
            return 2
        if str(conversation.state.execution_status).endswith("ERROR"):
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
