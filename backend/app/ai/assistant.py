"""AI assistant service: retrieval -> grounded LLM call -> citation validation.

Citation validation guarantees the answer never references a file that is not
in the indexed snapshot. Invalid references are dropped and reported back as
uncertainty instead of being shown to the user.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.context_builder import build_context, sanitize_question
from app.ai.prompts.prompts import ASSISTANT_SYSTEM_PROMPT
from app.ai.providers.base import ChatMessage
from app.ai.router.model_router import model_router
from app.models.models import (AiUsageLog, AnalysisResult, ApiEndpoint, DatabaseModel,
                               Repository, RepositoryFile)

_CITATION_RE = re.compile(
    r"`?([\w./\-]+\.(?:py|js|jsx|ts|tsx|mjs|go|rs|rb|java|php|cs|vue|sql))`?(?::(\d+))?"
)


@dataclass
class AssistantAnswer:
    answer: str
    citations: list[dict] = field(default_factory=list)
    dropped_citations: list[dict] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    uncertainty_note: str = ""
    latency_ms: int = 0
    context_files: list[str] = field(default_factory=list)


def validate_citations(answer: str, valid_paths: set[str]) -> tuple[list[dict], list[dict], str]:
    """Extract file references; keep only those present in the indexed snapshot."""
    kept: list[dict] = []
    dropped: list[dict] = []
    seen: set[str] = set()
    for match in _CITATION_RE.finditer(answer):
        path, line = match.group(1), match.group(2)
        # strip a possible leading `src/`-style variance: match on suffix
        candidates = [path] + [p for p in valid_paths if p.endswith(path)]
        real = next((c for c in candidates if c in valid_paths), None)
        if real:
            if real not in seen:
                seen.add(real)
                kept.append({"file_path": real, "line": int(line) if line else None})
        elif path not in seen:
            seen.add(path)
            dropped.append({"file_path": path, "line": int(line) if line else None})
    note = ""
    if dropped:
        note = (f"{len(dropped)} referenced file(s) could not be verified against the indexed "
                f"repository and were removed from the citation list.")
    return kept, dropped, note


def _repo_metadata(db: Session, repo: Repository, version_id: str) -> str:
    """Facts extracted by the indexer: description, languages, frameworks, APIs, models."""
    lines = [f"Repository: {repo.repo_owner}/{repo.repo_name}",
             f"GitHub URL: {repo.github_url}"]
    if repo.display_name:
        lines.append(f"Name: {repo.display_name}")
    if repo.description:
        lines.append(f"Description: {repo.description}")
    if repo.primary_language:
        lines.append(f"Primary language: {repo.primary_language}")
    if repo.languages:
        langs = ", ".join(f"{k} ({v})" if isinstance(v, (int, float)) else str(k)
                          for k, v in repo.languages.items())
        lines.append(f"Languages: {langs}")
    if repo.frameworks:
        lines.append(f"Frameworks/libraries: {', '.join(str(x) for x in repo.frameworks)}")
    endpoints = db.scalars(
        select(ApiEndpoint).where(ApiEndpoint.version_id == version_id).limit(30)).all()
    if endpoints:
        eps = "; ".join(f"{e.method} {e.path}" + (f" ({e.framework})" if e.framework else "")
                        for e in endpoints)
        lines.append(f"API endpoints: {eps}")
    models = db.scalars(
        select(DatabaseModel).where(DatabaseModel.version_id == version_id).limit(15)).all()
    if models:
        mods = ", ".join(m.name + (f" (table: {m.table_name})" if m.table_name else "")
                         for m in models)
        lines.append(f"Data models: {mods}")
    return "\n".join(lines)


def answer_question(db: Session, repo: Repository, version_id: str,
                    question: str, session_id: str | None = None,
                    user_id: str | None = None) -> AssistantAnswer:
    question = sanitize_question(question)
    chunks, context = build_context(db, version_id, question)

    metadata = _repo_metadata(db, repo, version_id)
    context = f"<repo-metadata>\n{metadata}\n</repo-metadata>\n\n{context}" if metadata else context

    messages = [
        ChatMessage(role="system", content=ASSISTANT_SYSTEM_PROMPT),
        ChatMessage(
            role="user",
            content=(
                f"You are answering questions about the GitHub repository "
                f"{repo.repo_owner}/{repo.repo_name}, which IS indexed and exists.\n\n"
                f"Question: {question}\n\n"
                f"Repository facts and source context:\n\n{context}"
            ),
        ),
    ]

    started = time.monotonic()
    try:
        response, provider = model_router.complete(
            "assistant", messages, repo_allows_cloud=repo.cloud_ai_allowed)
    except Exception as exc:  # noqa: BLE001 - degrade gracefully when all providers fail
        return AssistantAnswer(
            answer="",
            uncertainty_note=f"AI providers unavailable: {exc}. Deterministic search still works - "
                             f"try the Code Intelligence explorer.",
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    valid_paths = set(db.scalars(
        select(RepositoryFile.path).where(RepositoryFile.version_id == version_id)
    ).all())
    kept, dropped, note = validate_citations(response.text, valid_paths)

    db.add(AiUsageLog(
        user_id=user_id, repository_id=repo.id, provider=response.provider, model=response.model,
        task_type="assistant", prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
        cost_usd=provider.estimate_cost_usd(response.prompt_tokens, response.completion_tokens),
        latency_ms=response.latency_ms, ok=response.ok,
    ))
    if session_id:
        db.add(AnalysisResult(
            session_id=session_id, question=question, answer=response.text,
            citations=kept, dropped_citations=dropped, provider=response.provider,
            model=response.model, uncertainty_note=note,
            latency_ms=int((time.monotonic() - started) * 1000),
        ))
    db.commit()

    return AssistantAnswer(
        answer=response.text, citations=kept, dropped_citations=dropped,
        provider=response.provider, model=response.model, uncertainty_note=note,
        latency_ms=int((time.monotonic() - started) * 1000),
        context_files=[c.file_path for c in chunks],
    )
