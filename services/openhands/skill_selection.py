"""Small, deterministic lexical selector for progressive Agent Skills loading."""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable


STOP_WORDS = frozenset("""a an and are as at be before between by can could do does for from how i in into is it its me my of on or our please should the their them then this to use using we what when where which with would you your""".split())
ALWAYS_AVAILABLE = ("verification-before-completion",)
CORE_MCP_SERVERS = frozenset({"local-file-edit", "local-repo-context"})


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
    docs_query = ((terms & {"documentation", "docs", "reference"} and terms & {"library", "package", "api"})
                  or (terms & {"latest", "current", "up-to-date"} and terms & {"library", "package", "framework"}))
    if terms & {"remember", "memory", "recall", "checkpoint", "resume"} or tags.get("usememory") == "1":
        selected.add("local-memory")
    if (not docs_query and terms & {"web", "internet", "online", "research", "latest", "current", "browse", "search", "source"}) \
            or skills & {"technical-research", "literature-review", "technical-research"}:
        selected.add("local-web-search")
    if docs_query or "context7" in terms:
        selected.add("context7")
    if terms & {"browser", "playwright", "frontend", "website", "webpage", "screenshot", "visual", "ui"} \
            or skills & {"frontend-visual-testing", "accessibility-testing", "visual-verification"}:
        selected.add("npm-playwright-mcp")
    if terms & {"serena", "references", "callers", "implementations", "hierarchy", "rename", "refactor"} \
            or skills & {"architecture-design", "refactoring", "dependency-analysis"}:
        selected.add("serena")
    if tags.get("browserextension") == "1":
        selected.add("npm-browsermcp-mcp")
    if "github" in terms or "github-workflows" in skills:
        selected.add("github")
    if "mlflow" in terms or "mlflow" in skills:
        selected.add("mlflow")
    if terms & {"arxiv", "preprint", "preprints", "papers"} or skills & {"literature-review", "paper-implementation"}:
        selected.add("arxiv")
    if "sentry" in terms:
        selected.add("sentry")
    if "desktop-commander" in terms or {"desktop", "commander"} <= terms or tags.get("desktopcommander") == "1":
        selected.add("npm-wonderwhy-er-desktop-commander")
    if terms & {"postgres", "database", "sql", "query", "schema"}:
        selected.update(name for name in ("postgres", "database") if name in config)
    if tags.get("sshhost"):
        selected.add("ssh-hosts")
    return {name: server for name, server in config.items()
            if name in selected and (server.get("enabled", True) if isinstance(server, dict)
                                     else getattr(server, "enabled", True))}
