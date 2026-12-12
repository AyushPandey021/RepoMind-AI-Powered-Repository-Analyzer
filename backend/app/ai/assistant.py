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


_CREATOR_NOTE = ("Note: RepoMind reports the current GitHub owner. The original "
                 "creator is not verified and is not claimed here.")

_FACTUAL_PATTERNS: list[tuple[str, str]] = [
    (r"who\s+(owns|is the owner)|owner of (this|the) repo|whose repo", "owner"),
    (r"when.*(creat|made)|creation date", "created"),
    (r"(last\s+)?(updated|pushed|modified)|last commit", "updated"),
    (r"how many (files|symbols|endpoints|models|tests|directories)", "counts"),
    (r"(tech\s*stack|technolog|framework)", "tech"),
    (r"(programming\s+)?languages", "languages"),
    (r"licen[sc]e", "license"),
    (r"default branch", "branch"),
]


def _format_date(dt) -> str:
    return dt.strftime("%Y-%m-%d") if dt else "not recorded"


def _counts(db: Session, version_id: str) -> dict:
    from app.models.models import ApiEndpoint, CodeSymbol, DatabaseModel
    files = db.query(RepositoryFile).filter(RepositoryFile.version_id == version_id).count()
    symbols = (db.query(CodeSymbol).join(RepositoryFile, CodeSymbol.file_id == RepositoryFile.id)
               .filter(RepositoryFile.version_id == version_id).count())
    endpoints = db.query(ApiEndpoint).filter(ApiEndpoint.version_id == version_id).count()
    models = db.query(DatabaseModel).filter(DatabaseModel.version_id == version_id).count()
    tests = db.query(RepositoryFile).filter(RepositoryFile.version_id == version_id,
                                            RepositoryFile.is_test.is_(True)).count()
    return {"files": files, "symbols": symbols, "endpoints": endpoints,
            "models": models, "tests": tests}


def _factual_answer(db: Session, repo: Repository, version_id: str, question: str) -> str | None:
    """Deterministic answers for factual questions - no LLM involved.

    Returns None when the question is not a recognized factual lookup, so the
    LLM pipeline handles it. Every answer states its source; unknown facts are
    reported as unknown instead of being invented.
    """
    q = question.lower()
    intent = None
    for pattern, name in _FACTUAL_PATTERNS:
        if re.search(pattern, q):
            intent = name
            break
    if intent is None:
        return None

    if intent == "owner":
        return (f"The GitHub repository **{repo.repo_owner}/{repo.repo_name}** is owned by "
                f"**{repo.repo_owner}** (source: GitHub API metadata).\n\n{_CREATOR_NOTE}")
    if intent == "created":
        d = _format_date(repo.github_created_at)
        if d == "not recorded":
            return ("The creation date was not recorded for this snapshot. "
                    "Re-analyze the repository to capture GitHub metadata.")
        return (f"The repository was created on **{d}** (source: GitHub API metadata).\n\n"
                f"{_CREATOR_NOTE}")
    if intent == "updated":
        d = _format_date(repo.github_pushed_at or repo.github_updated_at)
        if d == "not recorded":
            return "The last-update date was not recorded for this snapshot."
        return f"The last push to GitHub was on **{d}** (source: GitHub API metadata)."
    if intent == "counts":
        c = _counts(db, version_id)
        return (f"Deterministic counts from the indexed snapshot:\n\n"
                f"- Files: **{c['files']}**\n- Symbols (functions/classes/methods): **{c['symbols']}**\n"
                f"- API endpoints: **{c['endpoints']}**\n- Database models: **{c['models']}**\n"
                f"- Test files: **{c['tests']}**")
    if intent == "tech":
        parts = []
        if repo.frameworks:
            parts.append("Frameworks/technologies: " + ", ".join(f"**{f}**" for f in repo.frameworks))
        if repo.primary_language:
            parts.append(f"Primary language: **{repo.primary_language}**")
        if not parts:
            return "No frameworks or technologies were detected in the indexed manifests."
        return "\n\n".join(parts) + "\n\n(source: manifest files and file scan)"
    if intent == "languages":
        if not repo.languages:
            return "No programming languages were detected in the indexed files."
        lines = [f"- **{lang}**: {pct}%" for lang, pct in repo.languages.items()]
        return "Language distribution (share of indexed files):\n\n" + "\n".join(lines)
    if intent == "license":
        return (f"License: **{repo.license}** (source: GitHub API metadata)."
                if repo.license else
                "No license was reported by the GitHub API for this repository.")
    if intent == "branch":
        return f"The default branch is **{repo.default_branch}** (source: GitHub API metadata)."
    return None


def _repo_metadata(db: Session, repo: Repository, version_id: str) -> str:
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
                    user_id: str | None = None,
                    history: list[dict] | None = None) -> AssistantAnswer:
    question = sanitize_question(question)
    started = time.monotonic()

    # Deterministic factual questions never reach the LLM (no hallucination risk).
    factual = _factual_answer(db, repo, version_id, question)
    if factual is not None:
        if session_id:
            db.add(AnalysisResult(
                session_id=session_id, question=question, answer=factual,
                citations=[], dropped_citations=[], provider="deterministic",
                model="", uncertainty_note="", latency_ms=0,
            ))
            db.commit()
        return AssistantAnswer(
            answer=factual, provider="deterministic", model="",
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    chunks, context = build_context(db, version_id, question)

    metadata = _repo_metadata(db, repo, version_id)
    context = f"<repo-metadata>\n{metadata}\n</repo-metadata>\n\n{context}" if metadata else context

    # Multi-turn: recent conversation turns give the model dialogue context.
    conversation = ""
    if history:
        turns = [h for h in history[-6:]
                 if isinstance(h, dict) and h.get("role") in ("user", "assistant")
                 and isinstance(h.get("content"), str)]
        conversation = "\n\n".join(
            f"{'User' if h['role'] == 'user' else 'Assistant (previous)'}: {h['content'][:500]}"
            for h in turns) + "\n\n"

    messages = [
        ChatMessage(role="system", content=ASSISTANT_SYSTEM_PROMPT),
        ChatMessage(
            role="user",
            content=(
                f"You are answering questions about the GitHub repository "
                f"{repo.repo_owner}/{repo.repo_name}, which IS indexed and exists.\n\n"
                + (f"Recent conversation:\n{conversation}" if conversation else "")
                + f"Question: {question}\n\n"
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
