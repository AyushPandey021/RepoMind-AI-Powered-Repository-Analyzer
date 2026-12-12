"""Test intelligence and documentation endpoints.

Deterministic data (test inventory, coverage gaps, generated docs) is served
from the index directly. LLM-backed sections (test recommendations, impact
narration) degrade gracefully: when no provider is reachable the response
carries the deterministic evidence plus an uncertainty note.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.router.model_router import model_router
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.models import AiUsageLog, Repository, RepositoryVersion, User
from app.services import docs_service, test_intelligence

router = APIRouter(prefix="/repos/{repo_id}", tags=["reports"])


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


@router.get("/tests")
def tests(repo_id: str, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)) -> dict:
    """Test files, their statically-traced source mapping, and coverage gaps."""
    _repo, version_id = _get_ready_repo(db, repo_id, user)
    inventory = test_intelligence.test_inventory(db, version_id)
    return {
        "test_files": inventory["test_files"],
        "total": inventory["total"],
        "coverage_gaps": test_intelligence.coverage_gaps(db, version_id),
    }


@router.get("/tests/recommendations")
def test_recommendations(repo_id: str, file_path: str = Query(min_length=1, max_length=1000),
                         user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)) -> dict:
    """LLM test scenarios for one file, grounded in its code and existing test conventions."""
    repo, version_id = _get_ready_repo(db, repo_id, user)
    messages = test_intelligence.build_recommendation_messages(db, version_id, file_path)
    if messages is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"File '{file_path}' is not part of the indexed repository")

    try:
        response, provider = model_router.complete(
            "test_recommendation", messages, repo_allows_cloud=repo.cloud_ai_allowed)
    except Exception as exc:  # noqa: BLE001 - deterministic features must keep working
        return {
            "file_path": file_path,
            "recommendation": "",
            "provider": "", "model": "", "latency_ms": 0,
            "uncertainty_note": f"AI providers unavailable: {exc}. "
                                "Static test inventory and coverage gaps remain available.",
        }

    db.add(AiUsageLog(
        user_id=user.id, repository_id=repo.id, provider=response.provider,
        model=response.model, task_type="test_recommendation",
        prompt_tokens=response.prompt_tokens, completion_tokens=response.completion_tokens,
        cost_usd=provider.estimate_cost_usd(response.prompt_tokens, response.completion_tokens),
        latency_ms=response.latency_ms, ok=response.ok,
    ))
    db.commit()
    return {
        "file_path": file_path,
        "recommendation": response.text,
        "provider": response.provider, "model": response.model,
        "latency_ms": response.latency_ms,
        "uncertainty_note": "",
    }


@router.get("/docs")
def generated_docs(repo_id: str, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict:
    """Deterministic documentation built from the index (no LLM in the loop)."""
    repo, version_id = _get_ready_repo(db, repo_id, user)
    sections = docs_service.generate_documentation(db, repo, version_id)
    return {"generated_at_version": version_id, "sections": sections}
