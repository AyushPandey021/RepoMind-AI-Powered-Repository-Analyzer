"""AI assistant endpoints and usage analytics."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant import answer_question
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.models import (
    AnalysisSession,
    Repository,
    RepositoryVersion,
    User,
)

router = APIRouter(prefix="/repos/{repo_id}/assistant", tags=["assistant"])
global_router = APIRouter(prefix="/assistant", tags=["assistant"])


class HistoryTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    # Recent conversation for multi-turn context (last few turns, client-trimmed)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=12)


class CitationOut(BaseModel):
    file_path: str
    line: int | None = None


class AskResponse(BaseModel):
    answer: str
    citations: list[CitationOut]
    dropped_citations: list[CitationOut]
    provider: str
    model: str
    uncertainty_note: str
    latency_ms: int
    context_files: list[str]


def _get_ready_repo(db: Session, repo_id: str, user: User) -> tuple[Repository, str]:
    repo = db.get(Repository, repo_id)
    if repo is None or repo.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.repository_id == repo_id)
        .order_by(RepositoryVersion.created_at.desc()).limit(1))
    if version is None or version.status.value != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT, "Repository is not indexed yet")
    return repo, version.id


@router.post("/query", response_model=AskResponse)
def ask(repo_id: str, body: AskRequest, user: User = Depends(get_current_user),
        db: Session = Depends(get_db)) -> AskResponse:
    repo, version_id = _get_ready_repo(db, repo_id, user)
    session = AnalysisSession(repository_id=repo.id, user_id=user.id,
                              title=body.question[:80])
    db.add(session)
    db.flush()
    result = answer_question(db, repo, version_id, body.question,
                             session_id=session.id, user_id=user.id,
                             history=[t.model_dump() for t in body.history])
    return AskResponse(
        answer=result.answer,
        citations=[CitationOut(**c) for c in result.citations],
        dropped_citations=[CitationOut(**c) for c in result.dropped_citations],
        provider=result.provider, model=result.model,
        uncertainty_note=result.uncertainty_note,
        latency_ms=result.latency_ms, context_files=result.context_files,
    )


@global_router.get("/providers/status")
def providers_status_global(user: User = Depends(get_current_user)) -> dict:
    return _providers_status()


@router.get("/providers/status")
def providers_status(user: User = Depends(get_current_user)) -> dict:
    """Which providers are configured/available. No source code leaves the system here."""
    return _providers_status()


def _providers_status() -> dict:
    from app.ai.router.model_router import model_router
    from app.core.config import settings

    status_map = {}
    for name in ("ollama", "gemini", "openai", "groq", "mistral"):
        provider = model_router.get(name)
        if provider is None:
            status_map[name] = {"configured": False, "cloud": True}
            continue
        configured = True if name == "ollama" else bool(provider.config.api_key)
        entry: dict = {"configured": configured, "cloud": provider.is_cloud}
        if configured and name == "ollama":
            entry["healthy"] = provider.health_check()
        status_map[name] = entry
    status_map["_cloud_enabled"] = settings.cloud_ai_enabled
    return status_map
