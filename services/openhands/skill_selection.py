"""Small, deterministic lexical selector for progressive Agent Skills loading."""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable


STOP_WORDS = frozenset("""a an and are as at be before between by can could do does for from how i in into is it its me my of on or our please should the their them then this to use using we what when where which with would you your""".split())
ALWAYS_AVAILABLE = ("verification-before-completion",)
CORE_MCP_SERVERS = frozenset({"local-file-edit", "local-repo-context"})
CAD_MCP_SERVERS = frozenset({"local-blender", "local-3mf-maker"})
ORCASLICER_MCP_SERVERS = frozenset({"local-orcaslicer"})


def _terms(value: str) -> set[str]:
    words = (word.lower().strip(".-") for word in re.findall(r"[a-zA-Z][a-zA-Z0-9+.#-]*", value))
    return {word for word in words if len(word) > 2 and word not in STOP_WORDS}


def rank_skills(skills: Iterable[dict[str, str]], query: str, limit: int = 4) -> list[str]:
    """Rank bundled skills using request terms, names, descriptions, and cues.

    ``skills`` entries have ``name``, ``description``, and optional ``content``.
    The selector only chooses candidates; the model still chooses whether to
    invoke a selected skill. Names and descriptions receive higher weight than
    body text to keep generic workflow vocabulary from dominating selection.
    """
    records = list(skills)
    query_terms = _terms(query)
    if not query_terms:
        return list(ALWAYS_AVAILABLE)
    document_terms = [_terms(row.get("name", "") + " " + row.get("description", "") + " "
                              + row.get("content", "")[:5000]) for row in records]
    frequency = Counter(term for doc in document_terms for term in doc)
    total = max(1, len(records))
    scores: list[tuple[float, str]] = []
    for row, terms in zip(records, document_terms):
        name_terms = _terms(row.get("name", "").replace("-", " "))
        description_terms = _terms(row.get("description", ""))
        content_terms = _terms(row.get("content", "")[:5000])
        score = 0.0
        for term in query_terms:
            if term in terms:
                idf = math.log(1 + (total + 1) / (frequency[term] + 1))
                score += idf * (5.0 if term in name_terms else 3.0 if term in description_terms else 0.08)
        if score:
            scores.append((score, row.get("name", "")))
    scores.sort(key=lambda item: (-item[0], item[1]))
    selected = [name for _, name in scores[:max(1, limit)]]
    available = {row.get("name") for row in records}
    return list(dict.fromkeys([*selected, *(name for name in ALWAYS_AVAILABLE if name in available)]))


def select_mcp_servers(config: dict, query: str, skill_names: Iterable[str], tags: dict | None = None) -> dict:
    """Expose only MCP servers relevant to this request while retaining core code tools."""
    tags = tags or {}
    terms = _terms(query)
    skills = set(skill_names)
    selected = set(CORE_MCP_SERVERS)
    # Keep the three-tool discovery facade available for capabilities first
    # requested on later turns; the upstream MCP catalog remains unloaded.
    selected.add("lazy-tools")
    docs_query = ((terms & {"documentation", "docs", "reference"} and terms & {"library", "package", "api"})
                  or (terms & {"latest", "current", "up-to-date"} and terms & {"library", "package", "framework"}))
    if terms & {"remember", "memory", "recall", "checkpoint", "resume"} or tags.get("usememory") == "1":
        selected.add("local-memory")
    if terms & {"file", "files", "filesystem", "directory", "directories", "folder", "folders"}:
        selected.add("local-filesystem")
    sequential_thinking_terms = {
        "sequential-thinking", "sequentialthinking", "reason", "reasoning", "think", "thinking",
    }
    complex_problem_terms = {
        "analyze", "analysis", "debug", "diagnose", "plan", "planning", "design", "compare",
        "evaluate", "solve",
    }
    if (terms & sequential_thinking_terms
            or (terms & {"complex", "detailed", "multi-step"} and terms & complex_problem_terms)):
        selected.add("sequential-thinking")
    if (not docs_query and terms & {"web", "internet", "online", "research", "latest", "browse", "search", "sources"}) \
            or skills & {"technical-research", "literature-review", "technical-research"}:
        selected.add("local-web-search")
    if docs_query or "context7" in terms:
        selected.add("context7")
    capability_discovery = (
        terms & {"discover", "find", "locate", "search"}
        and terms & {"tool", "tools", "mcp", "capability", "capabilities", "catalog"}
    )
    if "lazy-tool" in terms or capability_discovery:
        selected.add("lazy-tools")
    if terms & {"browser", "playwright", "frontend", "website", "webpage", "webgl", "screenshot", "ui"} \
            or skills & {"frontend-visual-testing", "accessibility-testing", "visual-verification"}:
        selected.add("npm-playwright-mcp")
    if terms & {"serena", "references", "callers", "implementations", "hierarchy", "rename", "refactor"} \
            or skills & {"architecture-design", "refactoring", "dependency-analysis"}:
        selected.add("serena")
    if (tags.get("browserextension") == "1" or "browsermcp" in terms
            or {"browser", "extension"} <= terms):
        selected.add("npm-browsermcp-mcp")
    if "github" in terms or "github-workflows" in skills:
        selected.add("github")
    if terms & {"mlflow", "mlflow-mcp"} or "mlflow" in skills:
        selected.add("mlflow")
    paper_search = terms & {"arxiv", "preprint", "preprints", "paper", "papers"}
    literature_skill = skills & {"literature-review", "paper-implementation"}
    if paper_search or literature_skill:
        selected.add("arxiv")
        if "paperswithcode" in config:
            selected.add("paperswithcode")
    if terms & {"research", "author", "authors", "conference", "conferences",
                "dataset", "datasets", "benchmark", "benchmarks", "method", "methods"}:
        selected.add("paperswithcode")
    if "sentry" in terms:
        selected.add("sentry")
    if "desktop-commander" in terms or {"desktop", "commander"} <= terms or tags.get("desktopcommander") == "1":
        selected.add("npm-wonderwhy-er-desktop-commander")
    if terms & {"postgres", "database", "sql", "query", "schema"}:
        selected.update(name for name in ("postgres", "database") if name in config)
    if tags.get("sshhost") or terms & {"ssh", "ssh-host", "jetson"}:
        selected.add("ssh-hosts")
    if (terms & {"unity", "unity3d", "unityeditor", "gameobject"}
            or tags.get("unitymcp") == "1"):
        selected.update(("unity-mcp", "unity-mcp-resources"))
    if tags.get("gamedevtools") == "1":
        selected.update(("game-assets-mcp", "local-blender", "local-web-search"))
    if tags.get("unitydevtools") == "1":
        selected.update(("unity-mcp", "unity-mcp-resources"))
    if (terms & {"unreal", "unrealengine", "unrealeditor", "uproject"}
            or tags.get("unrealdevtools") == "1"):
        selected.add("unreal-mcp")
    if "game-asset-library" in skills:
        selected.add("game-assets-mcp")
    cad_keywords = {"blender", "3mf", "stl", "mesh", "meshes", "cad", "gcode", "slicer", "orca",
                    "orcaslicer", "filament", "printer", "print", "sculpt", "geometry", "mechanical",
                    "porsche", "porche", "vehicle", "automotive", "car", "cars"}
    modeling_terms = {"model", "modeling", "modelling", "render", "design", "refine", "improve", "build"}
    if (terms & cad_keywords or ({"3d", "part", "object"} & terms and terms & modeling_terms)
            or tags.get("cadtools") == "1"
            or skills & {"3d-modeling", "cad-design", "mechanical-cad", "blender-modeling"}):
        selected.update(CAD_MCP_SERVERS)
    if "blender-mcp" in skills:
        selected.add("local-blender")
    if (terms & {"orca", "orcaslicer", "slicer", "slice", "printer", "printing", "gcode", "filament"}
            or tags.get("orcamcp") == "1"):
        selected.update(ORCASLICER_MCP_SERVERS)
    return {name: server for name, server in config.items()
            if name in selected and (server.get("enabled", True) if isinstance(server, dict)
                                     else getattr(server, "enabled", True))}
