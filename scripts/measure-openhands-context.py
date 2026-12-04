"""Measure skill prompt overhead with the running local llama.cpp tokenizer."""
import json
import os
import urllib.request
from pathlib import Path

from openhands.sdk import AgentContext
from openhands.sdk.skills import Skill


WORKSPACE = Path(os.environ["OPENHANDS_WORKSPACE_PATH"])
TOKENIZE_URL = os.environ.get("TOKENIZE_URL", "http://llama-server:8080/tokenize")
MODEL = os.environ.get("TOKENIZE_MODEL", "local-model")


def token_count(text: str) -> int:
    req = urllib.request.Request(
        TOKENIZE_URL,
        data=json.dumps({"model": MODEL, "content": text}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return len(json.load(response)["tokens"])


def main() -> None:
    user_context = AgentContext(load_user_skills=True)
    project_context = AgentContext(load_project_skills=True)
    selected_names = ("systematic-debugging", "computer-vision", "model-evaluation",
                      "frontend-visual-testing", "repository-exploration")
    selected_paths = [WORKSPACE / "config/openhands-skills" / name / "SKILL.md" for name in selected_names]
    selected = [Skill.load(path, strict=True) for path in selected_paths]
    selected_context = AgentContext(skills=selected)
    all_metadata = user_context.get_system_message_suffix() or ""
    selected_metadata = selected_context.get_system_message_suffix() or ""
    eager_content = "\n\n".join(skill.content for skill in user_context.skills)
    projects = "\n\n".join(skill.content for skill in project_context.skills)
    counts = {
        "user_skill_count": len(user_context.skills),
        "project_skill_count": len(project_context.skills),
        "eager_metadata_tokens": token_count(all_metadata),
        "selected_metadata_tokens": token_count(selected_metadata),
        "eager_full_skill_content_tokens": token_count(eager_content),
        "project_skill_content_tokens": token_count(projects),
        "selected_skill_content_tokens": token_count("\n\n".join(skill.content for skill in selected)),
    }
    counts["context_windows"] = {
        str(size): {
            "eager_skill_metadata_percent": round(100 * counts["eager_metadata_tokens"] / size, 2),
            "selected_metadata_percent": round(100 * counts["selected_metadata_tokens"] / size, 2),
            "eager_full_content_percent": round(100 * counts["eager_full_skill_content_tokens"] / size, 2),
        }
        for size in (8192, 16384, 32768, 65536, 120000)
    }
    counts["method"] = "llama.cpp /tokenize endpoint using the active local model tokenizer; counts skill context only, excluding base prompt and MCP schemas"
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
