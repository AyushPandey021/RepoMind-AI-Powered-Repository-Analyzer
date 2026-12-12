"""Code intelligence, search, graph and impact endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.prompts.prompts import IMPACT_SYSTEM_PROMPT
from app.ai.providers.base import ChatMessage
from app.ai.router.model_router import model_router
from app.api.deps import get_current_user
from app.db.session import get_db
from app.graph.service import RepoGraph, match_http_calls_to_endpoints
from app.models.models import (
    AiUsageLog,
    ApiEndpoint,
    CodeSymbol,
    DatabaseModel,
    Repository,
    RepositoryFile,
    RepositoryVersion,
    User,
)

router = APIRouter(prefix="/repos/{repo_id}", tags=["intelligence"])


def _latest_version(db: Session, repo_id: str) -> RepositoryVersion:
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.repository_id == repo_id)
        .order_by(RepositoryVersion.created_at.desc()).limit(1)
    )
    if version is None or version.status.value != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Repository is not indexed yet (or indexing failed)")
    return version


class SymbolOut(BaseModel):
    id: str
    name: str
    kind: str
    line_start: int
    line_end: int
    signature: str
    parent_name: str
    file_path: str
    language: str


class EndpointOut(BaseModel):
    id: str
    method: str
    path: str
    framework: str
    line_start: int
    file_path: str
    file_id: str


class ModelOut(BaseModel):
    id: str
    name: str
    table_name: str
    orm: str
    columns: list
    line_start: int
    file_path: str


@router.get("/symbols", response_model=list[SymbolOut])
def list_symbols(repo_id: str, kind: str | None = None, q: str | None = None,
                 limit: int = Query(200, le=1000),
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> list[SymbolOut]:
    version = _latest_version(db, repo_id)
    stmt = (select(CodeSymbol, RepositoryFile)
            .join(RepositoryFile, CodeSymbol.file_id == RepositoryFile.id)
            .where(RepositoryFile.version_id == version.id))
    if kind:
        stmt = stmt.where(CodeSymbol.kind == kind)
    if q:
        stmt = stmt.where(CodeSymbol.name.ilike(f"%{q}%"))
    rows = db.execute(stmt.limit(limit)).all()
    return [SymbolOut(
        id=s.id, name=s.name, kind=s.kind, line_start=s.line_start, line_end=s.line_end,
        signature=s.signature, parent_name=s.parent_name, file_path=f.path, language=f.language,
    ) for s, f in rows]


@router.get("/endpoints", response_model=list[EndpointOut])
def list_endpoints(repo_id: str, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> list[EndpointOut]:
    version = _latest_version(db, repo_id)
    rows = db.execute(
        select(ApiEndpoint, RepositoryFile)
        .join(RepositoryFile, ApiEndpoint.file_id == RepositoryFile.id)
        .where(ApiEndpoint.version_id == version.id)
        .order_by(ApiEndpoint.path)
    ).all()
    return [EndpointOut(
        id=e.id, method=e.method, path=e.path, framework=e.framework,
        line_start=e.line_start, file_path=f.path, file_id=f.id,
    ) for e, f in rows]


@router.get("/models", response_model=list[ModelOut])
def list_models(repo_id: str, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> list[ModelOut]:
    version = _latest_version(db, repo_id)
    rows = db.execute(
        select(DatabaseModel, RepositoryFile)
        .join(RepositoryFile, DatabaseModel.file_id == RepositoryFile.id)
        .where(DatabaseModel.version_id == version.id)
    ).all()
    return [ModelOut(
        id=m.id, name=m.name, table_name=m.table_name, orm=m.orm, columns=m.columns or [],
        line_start=m.line_start, file_path=f.path,
    ) for m, f in rows]


@router.get("/search")
def search(repo_id: str, q: str = Query(min_length=2, max_length=200),
           user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> dict:
    """Hybrid deterministic search: symbols + file paths + file content."""
    version = _latest_version(db, repo_id)
    symbol_hits = db.execute(
        select(CodeSymbol, RepositoryFile)
        .join(RepositoryFile, CodeSymbol.file_id == RepositoryFile.id)
        .where(RepositoryFile.version_id == version.id,
               or_(CodeSymbol.name.ilike(f"%{q}%"), CodeSymbol.signature.ilike(f"%{q}%")))
        .limit(25)
    ).all()
    path_hits = db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version.id,
                                     RepositoryFile.path.ilike(f"%{q}%")).limit(15)
    ).all()
    content_hits = db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version.id,
                                     RepositoryFile.content.ilike(f"%{q}%")).limit(15)
    ).all()
    path_ids = {f.id for f in path_hits}
    files_out = [{"id": f.id, "path": f.path, "language": f.language} for f in path_hits]
    files_out += [{"id": f.id, "path": f.path, "language": f.language}
                  for f in content_hits if f.id not in path_ids]
    return {
        "query": q,
        "symbols": [{"name": s.name, "kind": s.kind, "file_path": f.path,
                     "line": s.line_start, "signature": s.signature}
                    for s, f in symbol_hits],
        "files": files_out,
    }


@router.get("/graph")
def architecture_graph(repo_id: str, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> dict:
    version = _latest_version(db, repo_id)
    graph = RepoGraph(version.id, db)
    payload = graph.architecture_payload()
    payload["flow_frontend_backend"] = match_http_calls_to_endpoints(db, version.id)
    return payload


@router.get("/impact/{file_path:path}")
def impact(repo_id: str, file_path: str, explain: bool = False,
           user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> dict:
    version = _latest_version(db, repo_id)
    graph = RepoGraph(version.id, db)
    if file_path not in graph.g:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"File '{file_path}' is not part of the dependency graph")
    summary = graph.impact_summary(file_path)
    # related tests: test files whose imports reach the target
    related_tests = [p for p in graph.dependents_of(file_path, transitive=True)
                     if graph.g.nodes[p].get("is_test")]
    summary["related_tests"] = related_tests
    endpoints = db.execute(
        select(ApiEndpoint, RepositoryFile)
        .join(RepositoryFile, ApiEndpoint.file_id == RepositoryFile.id)
        .where(ApiEndpoint.version_id == version.id,
               RepositoryFile.path == file_path)
    ).all()
    summary["endpoints_in_file"] = [
        {"method": e.method, "path": e.path, "file_path": f.path} for e, f in endpoints]

    if explain:
        summary.update(_impact_explanation(db, user, repo_id, version.id, file_path, summary))
    return summary


def _impact_explanation(db: Session, user: User, repo_id: str, version_id: str,
                        file_path: str, summary: dict) -> dict:
    """Optional LLM narration over the deterministic impact summary.

    Repository content is treated as inert data (see IMPACT_SYSTEM_PROMPT);
    the model only narrates the evidence, it cannot add dependencies.
    """
    repo = db.get(Repository, repo_id)
    if repo is None:
        return {}
    target = db.scalar(select(RepositoryFile).where(
        RepositoryFile.version_id == version_id, RepositoryFile.path == file_path))
    target_content = (target.content or "")[:5000] if target else ""
    dependents = summary.get("direct_dependents", [])[:10]
    indirect = summary.get("indirect_dependents", [])[:10]
    tests = summary.get("related_tests", [])[:10]
    user_content = (
        f"File that will be changed:\n"
        f'<file path="{file_path}">\n{target_content}\n</file>\n\n'
        f"Files that directly import it: {', '.join(dependents) or '(none)'}\n"
        f"Files that depend on it transitively: {', '.join(indirect) or '(none)'}\n"
        f"Related test files: {', '.join(tests) or '(none)'}"
    )
    messages = [
        ChatMessage(role="system", content=IMPACT_SYSTEM_PROMPT),
        ChatMessage(role="user", content=user_content),
    ]
    try:
        response, provider = model_router.complete(
            "impact_analysis", messages, repo_allows_cloud=repo.cloud_ai_allowed)
    except Exception as exc:  # noqa: BLE001 - static summary must still be returned
        return {"ai_explanation": "", "uncertainty_note":
                f"AI explanation unavailable: {exc}. The static analysis above is complete."}

    db.add(AiUsageLog(
        user_id=user.id, repository_id=repo.id, provider=response.provider,
        model=response.model, task_type="impact_analysis",
        prompt_tokens=response.prompt_tokens, completion_tokens=response.completion_tokens,
        cost_usd=provider.estimate_cost_usd(response.prompt_tokens, response.completion_tokens),
        latency_ms=response.latency_ms, ok=response.ok,
    ))
    db.commit()
    return {"ai_explanation": response.text, "uncertainty_note": ""}


@router.get("/stats")
def repo_stats(repo_id: str, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    version = _latest_version(db, repo_id)
    files = db.scalar(select(func.count()).select_from(RepositoryFile)
                      .where(RepositoryFile.version_id == version.id))
    symbols = db.scalar(select(func.count()).select_from(CodeSymbol)
                        .join(RepositoryFile, CodeSymbol.file_id == RepositoryFile.id)
                        .where(RepositoryFile.version_id == version.id))
    endpoints = db.scalar(select(func.count()).select_from(ApiEndpoint)
                          .where(ApiEndpoint.version_id == version.id))
    models = db.scalar(select(func.count()).select_from(DatabaseModel)
                       .where(DatabaseModel.version_id == version.id))
    test_files = db.scalar(select(func.count()).select_from(RepositoryFile)
                           .where(RepositoryFile.version_id == version.id,
                                  RepositoryFile.is_test.is_(True)))
    graph = RepoGraph(version.id, db)
    return {"files": files, "symbols": symbols, "endpoints": endpoints,
            "models": models, "test_files": test_files, "layers": graph.layer_stats()}


@router.get("/metadata")
def repo_metadata(repo_id: str, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Deterministic repository facts. Every value comes from the GitHub API
    or the indexed snapshot - nothing here is LLM-generated.

    Note: `owner` is the current GitHub owner; the original creator is not
    verified and never claimed.
    """
    repo = db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")
    version = _latest_version(db, repo_id)
    graph = RepoGraph(version.id, db)
    files = db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version.id)
    ).all()
    symbols = db.scalar(select(func.count()).select_from(CodeSymbol)
                        .join(RepositoryFile, CodeSymbol.file_id == RepositoryFile.id)
                        .where(RepositoryFile.version_id == version.id))
    endpoints = db.scalar(select(func.count()).select_from(ApiEndpoint)
                          .where(ApiEndpoint.version_id == version.id))
    models = db.scalar(select(func.count()).select_from(DatabaseModel)
                       .where(DatabaseModel.version_id == version.id))
    test_files = [f.path for f in files if f.is_test]

    from app.scanner.dependencies import detect_test_frameworks
    manifest_like = [{"path": f.path, "content": f.content} for f in files
                     if f.is_config or f.path in ("package.json", "requirements.txt",
                                                  "pyproject.toml", "go.mod", "Cargo.toml")]
    return {
        "identity": {
            "full_name": f"{repo.repo_owner}/{repo.repo_name}",
            "owner": repo.repo_owner,
            "description": repo.description,
            "github_url": repo.github_url,
            "default_branch": repo.default_branch,
            "license": repo.license,
            "stars": repo.stars,
            "open_issues": repo.open_issues,
        },
        "dates": {
            "created_at": repo.github_created_at.isoformat() if repo.github_created_at else None,
            "updated_at": repo.github_updated_at.isoformat() if repo.github_updated_at else None,
            "pushed_at": repo.github_pushed_at.isoformat() if repo.github_pushed_at else None,
            "indexed_at": version.created_at.isoformat(),
            "note": ("Dates come from the GitHub API for the current owner. "
                     "The original creator is not verified."),
        },
        "languages": repo.languages or {},
        "primary_language": repo.primary_language,
        "frameworks": repo.frameworks or [],
        "test_frameworks": detect_test_frameworks(manifest_like),
        "dependencies": version.dependencies or {},
        "counts": {
            "files": len(files),
            "directories": len({f.path.rsplit("/", 1)[0] for f in files if "/" in f.path}),
            "symbols": symbols,
            "api_endpoints": endpoints,
            "db_models": models,
            "test_files": len(test_files),
            "layers": graph.layer_stats(),
        },
        "test_files": test_files[:100],
    }


@router.get("/overview")
def repo_overview(repo_id: str, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict:
    """Rich overview payload: README preview, directory breakdown, largest files."""
    version = _latest_version(db, repo_id)
    rows = db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version.id)
    ).all()

    readme = next(
        (f for f in rows if f.path.lower() in ("readme.md", "readme.markdown", "readme")),
        None,
    )
    readme_out = None
    if readme:
        excerpt = readme.content[:4000]
        if len(readme.content) > 4000:
            excerpt += "\n\n_...truncated — open the Files tab for the full content._"
        readme_out = {"path": readme.path, "excerpt": excerpt}

    dir_stats: dict[str, dict] = {}
    for f in rows:
        top = f.path.split("/")[0] if "/" in f.path else "."
        entry = dir_stats.setdefault(top, {"dir": top, "files": 0, "bytes": 0, "languages": {}})
        entry["files"] += 1
        entry["bytes"] += f.size_bytes
        if f.language:
            entry["languages"][f.language] = entry["languages"].get(f.language, 0) + 1
    directories = sorted(dir_stats.values(), key=lambda d: -d["files"])[:12]
    for d in directories:
        d["languages"] = sorted(d["languages"].items(), key=lambda kv: -kv[1])[:3]

    largest = sorted(rows, key=lambda f: -f.size_bytes)[:8]
    largest_out = [{"path": f.path, "size_bytes": f.size_bytes, "language": f.language}
                   for f in largest]

    code_files = sum(1 for f in rows if f.language and f.language != "markdown")
    return {
        "readme": readme_out,
        "directories": directories,
        "largest_files": largest_out,
        "total_files": len(rows),
        "code_files": code_files,
        "doc_files": len(rows) - code_files,
    }
