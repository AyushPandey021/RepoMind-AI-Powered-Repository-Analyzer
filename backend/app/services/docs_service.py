"""Deterministic technical documentation generator.

Every section is derived from indexed facts (metadata, parsers, dependency
graph) with file references. No LLM involved: documentation must never state
anything the index cannot back up. Bounded output for large repositories.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph.service import RepoGraph, match_http_calls_to_endpoints
from app.models.models import (
    ApiEndpoint,
    DatabaseModel,
    Repository,
    RepositoryFile,
)


def _load(db: Session, version_id: str) -> tuple[list[RepositoryFile], list[ApiEndpoint],
                                                 list[DatabaseModel]]:
    files = db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version_id)
    ).all()
    endpoints = db.scalars(
        select(ApiEndpoint).where(ApiEndpoint.version_id == version_id)
        .order_by(ApiEndpoint.path)
    ).all()
    models = db.scalars(
        select(DatabaseModel).where(DatabaseModel.version_id == version_id)
    ).all()
    return files, endpoints, models


def generate_documentation(db: Session, repo: Repository, version_id: str) -> list[dict]:
    """Return ordered documentation sections as {title, markdown}."""
    files, endpoints, models = _load(db, version_id)
    graph = RepoGraph(version_id, db)
    stats = graph.layer_stats()
    languages = repo.languages or {}
    top_langs = sorted(languages.items(), key=lambda kv: -kv[1])[:6]
    sections: list[dict] = []

    # -- Overview ---------------------------------------------------------
    lines = [
        f"**{repo.display_name}**" + (f" - {repo.description}" if repo.description else ""),
        "",
        f"- Primary language: {repo.primary_language or 'unknown'}",
        "- Languages by size: " + (", ".join(f"{n} ({sz:,} bytes)" for n, sz in top_langs)
                                    or "none detected"),
        "- Detected frameworks: " + (", ".join(repo.frameworks) or "none detected"),
        f"- Indexed files: {len(files)}",
        f"- API endpoints: {len(endpoints)} | Database models: {len(models)}",
        "- Layers: " + ", ".join(f"{k}: {v}" for k, v in sorted(stats.items())),
    ]
    tests = [f for f in files if f.is_test]
    lines.append(f"- Test files: {len(tests)}")
    sections.append({"title": "Repository overview", "markdown": "\n".join(lines)})

    # -- Architecture -------------------------------------------------------
    lines = ["File-level dependency structure (static imports only):", ""]
    for layer in sorted(stats):
        layer_files = sorted(
            f.path for f in files if f.layer == layer)[:15]
        lines.append(f"**{layer}** ({stats[layer]} files): "
                     + (", ".join(f"`{p}`" for p in layer_files)
                        + (" ..." if stats[layer] > len(layer_files) else "") if layer_files
                        else "(none)"))
        lines.append("")
    flows = match_http_calls_to_endpoints(db, version_id)
    if flows:
        lines.append("Frontend -> backend call paths (inferred from HTTP usage):")
        lines[:0] = []
        for flow in flows[:15]:
            lines.append(f"- `{flow['frontend_file']}` -> "
                         f"`{flow['endpoint_method']} {flow['endpoint_path']}`")
        lines.append("")
        lines.append("_These edges are inferred from HTTP calls and are heuristic, not "
                     "import-verified._")
    sections.append({"title": "Architecture", "markdown": "\n".join(lines)})

    # -- API --------------------------------------------------------------
    if endpoints:
        lines = ["| Method | Path | Framework | Location |", "|---|---|---|---|"]
        for e in endpoints[:80]:
            file_path = next((f.path for f in files if f.id == e.file_id), "?")
            lines.append(f"| {e.method} | `{e.path}` | {e.framework} | "
                         f"`{file_path}:{e.line_start}` |")
        if len(endpoints) > 80:
            lines.append(f"_...and {len(endpoints) - 80} more._")
        sections.append({"title": "API endpoints", "markdown": "\n".join(lines)})

    # -- Database -----------------------------------------------------------
    if models:
        lines = []
        for m in models[:50]:
            file_path = next((f.path for f in files if f.id == m.file_id), "?")
            cols = ", ".join(f"{c['name']}: {c['type']}" for c in (m.columns or [])[:15])
            lines.append(f"### `{m.name}` (table `{m.table_name}`, {m.orm})")
            lines.append(f"Defined in `{file_path}:{m.line_start}`. Columns: {cols or '(none parsed)'}")
            lines.append("")
        sections.append({"title": "Database models", "markdown": "\n".join(lines)})

    # -- Testing ------------------------------------------------------------
    lines = []
    if tests:
        lines.append("Existing test files:")
        for t in tests[:20]:
            exercised = sorted(
                p for p in graph.dependencies_of(t.path, transitive=True)
                if p in graph.g and not graph.g.nodes[p].get("is_test"))
            lines.append(f"- `{t.path}`" + (f" -> exercises {len(exercised)} source file(s)"
                                            if exercised else " -> no statically traceable source"))
    else:
        lines.append("No test files were detected in this repository.")
    sections.append({"title": "Testing", "markdown": "\n".join(lines)})

    # -- Onboarding -----------------------------------------------------------
    configs = sorted(f.path for f in files if f.is_config)[:15]
    entry_points = sorted(
        f.path for f in files
        if f.path.split("/")[-1] in {"main.py", "app.py", "manage.py", "index.ts",
                                     "index.tsx", "main.tsx", "server.js", "wsgi.py"}
    )[:10]
    lines = ["Suggested reading order:", ""]
    for i, p in enumerate(entry_points, 1):
        lines.append(f"{i}. `{p}` - application entry point")
    if configs:
        lines.append("")
        lines.append("Configuration files: " + ", ".join(f"`{p}`" for p in configs))
    if not entry_points:
        lines.append("No conventional entry-point files were detected; "
                     "start from the repository root README.")
    sections.append({"title": "Developer onboarding", "markdown": "\n".join(lines)})

    return sections
