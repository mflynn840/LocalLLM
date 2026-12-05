"""Check the required catalog through the installed OpenHands skill loader."""
import json
import os
from pathlib import Path
from openhands.sdk import AgentContext
from openhands.sdk.skills import Skill
from openhands.sdk.skills.execute import render_content_with_commands

workspace = Path(os.environ["OPENHANDS_WORKSPACE_PATH"])
bundle = Path.home() / ".agents/skills"
catalog = json.loads((workspace / "config/openhands-skill-inventory.json").read_text())
required = [name for group in catalog.values() for name in group]
assert len(required) == len(set(required)) == 141
loaded = {skill.name: skill for skill in AgentContext(load_user_skills=True).skills}
for name in required:
    source = bundle / name / "SKILL.md"
    declared = Skill.load(source, strict=True)
    skill = loaded[name]
    assert declared.name == name and declared.description and not skill.disable_model_invocation, name
    assert skill.content == declared.content, name
    assert render_content_with_commands(skill.content, working_dir=workspace).strip(), name
print(f"OpenHands discovered and rendered all {len(required)} requested workflows.")
