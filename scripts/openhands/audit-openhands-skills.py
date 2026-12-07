#!/usr/bin/env python3
"""Validate and classify bundled Agent Skills; optionally write the skill registry."""
import argparse
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "config/openhands-skills"
REGISTRY = ROOT / "config/openhands-skill-registry.json"

TOOL_INTEGRATED = {
    "repository-exploration", "systematic-debugging", "model-evaluation", "benchmark-design",
    "mlflow", "docker-engineering", "jetson-development", "unity-mcp-orchestrator",
    "orcaslicer-mcp", "blender-mcp", "llm-agent-development",
}
EXECUTABLE = {
    "benchmark-design", "model-evaluation", "repository-exploration",
    "systematic-debugging", "llm-agent-development",
}
REFERENCE = {
    "python-engineering", "python-uv", "pytest", "cpp-engineering", "cmake",
    "cuda-programming", "gpu-engineering", "powershell", "shell-scripting",
}


def description(text: str) -> str:
    if not text.startswith("---\n"):
        raise ValueError("SKILL.md must start with YAML frontmatter")
    frontmatter = text.split("\n---", 1)[0]
    match = re.search(r"(?ms)^description:\s*(.+?)(?=\n[^ ]|\Z)", frontmatter)
    if not match:
        raise ValueError("missing description metadata")
    result = " ".join(line.strip() for line in match.group(1).splitlines()).strip().strip('"')
    if len(result.split()) > 25:
        raise ValueError("description must be at most 25 words")
    if not result.lower().startswith("use when "):
        raise ValueError('description must start with "Use when"')
    return result


def classify(name: str, content: str) -> str:
    has_resources = any((BUNDLE / name / folder).exists() for folder in
                         ("scripts", "references", "examples", "templates", "assets", "tests"))
    has_resources = has_resources or "capability-tools.md" in content
    if name in TOOL_INTEGRATED and has_resources:
        return "hybrid skill"
    if name in TOOL_INTEGRATED:
        return "tool-integrated skill"
    if name in EXECUTABLE or "openhands-cap " in content:
        return "executable workflow skill"
    if name in REFERENCE:
        return "reference-oriented skill"
    return "instructional skill"


def build() -> dict:
    entries = []
    for skill_file in sorted(BUNDLE.glob("*/SKILL.md")):
        name = skill_file.parent.name
        content = skill_file.read_text(encoding="utf-8")
        desc = description(content)
        resources = [p.relative_to(skill_file.parent).as_posix() for p in sorted(skill_file.parent.rglob("*"))
                     if p.is_file() and p.name != "SKILL.md"]
        normalized = content.lower()
        entries.append({
            "name": name,
            "description": desc,
            "type": classify(name, content),
            "activation": desc,
            "resources": resources,
            "quality_checks": {
                "trigger_description": len(desc.split()) <= 25 and desc.lower().startswith("use when "),
                "skill_specific_guidance": len(normalized.split()) >= 25,
                "supporting_resources_referenced": bool(resources) and any(Path(p).stem in content for p in resources),
            },
        })
    names = [row["name"] for row in entries]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate skill names found")
    return {"schema_version": 1, "skill_count": len(entries), "skills": entries}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help=f"Write {REGISTRY.relative_to(ROOT)}")
    args = parser.parse_args()
    registry = build()
    counts = {}
    for row in registry["skills"]:
        counts[row["type"]] = counts.get(row["type"], 0) + 1
    if args.write:
        REGISTRY.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")
    incomplete = sum(not all(row["quality_checks"][key] for key in
                             ("trigger_description", "skill_specific_guidance"))
                     for row in registry["skills"])
    resource_unlinked = sum(bool(row["resources"]) and not row["quality_checks"]["supporting_resources_referenced"]
                            for row in registry["skills"])
    print(json.dumps({"skill_count": registry["skill_count"], "classification": counts,
                      "skills_missing_trigger_or_specific_guidance": incomplete,
                      "resource_packages_with_missing_links": resource_unlinked,
                      "registry": str(REGISTRY) if args.write else None}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
