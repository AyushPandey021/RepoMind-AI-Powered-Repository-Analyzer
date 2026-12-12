"""Repository management endpoints: create, list, detail, delete, re-analyze, status."""
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.models import (
    IndexingJob,
    JobStatus,
    Repository,
    RepositoryFile,
    RepositoryVersion,
    User,
)
from app.scanner.url_validator import InvalidRepositoryUrl, validate_github_url
from app.services.indexing_service import run_indexing
from app.workers.queue import job_queue

router = APIRouter(prefix="/repositories", tags=["repositories"])


class CreateRepositoryRequest(BaseModel):
    url: str = Field(min_length=10, max_length=500)
    # Per-repository opt-in for cloud AI providers (server-side CLOUD_AI_ENABLED
    # must also be true). Source code is only sent to cloud models when this is set.
    cloud_ai_allowed: bool = False


class RepositoryOut(BaseModel):
    id: str
    github_url: str
    repo_owner: str
    repo_name: str
    display_name: str
    description: str
    primary_language: str
    languages: dict
    frameworks: list
    cloud_ai_allowed: bool
    status: str
    file_count: int
    created_at: datetime


class FileNode(BaseModel):
    id: str
    path: str
    language: str
    size_bytes: int
    is_test: bool
    is_config: bool
    layer: str


class JobOut(BaseModel):
    id: str
    status: JobStatus
    stage: str
    progress: int
    error_message: str


def _latest_version(db: Session, repo_id: str) -> RepositoryVersion | None:
    return db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.repository_id == repo_id)
        .order_by(RepositoryVersion.created_at.desc()).limit(1)
    )


def _repo_out(db: Session, repo: Repository) -> RepositoryOut:
    version = _latest_version(db, repo.id)
    return RepositoryOut(
        id=repo.id, github_url=repo.github_url, repo_owner=repo.repo_owner,
        repo_name=repo.repo_name, display_name=repo.display_name or f"{repo.repo_owner}/{repo.repo_name}",
        description=repo.description, primary_language=repo.primary_language,
        languages=repo.languages or {}, frameworks=repo.frameworks or [],
        cloud_ai_allowed=repo.cloud_ai_allowed,
        status=version.status.value if version else "pending",
        file_count=version.file_count if version else 0,
        created_at=repo.created_at,
    )


def _get_owned_repo(db: Session, repo_id: str, user: User) -> Repository:
    repo = db.get(Repository, repo_id)
    if repo is None or repo.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")
    return repo


@router.post("", response_model=RepositoryOut, status_code=status.HTTP_202_ACCEPTED)
def create_repository(
    body: CreateRepositoryRequest,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryOut:
    try:
        parsed = validate_github_url(body.url)
    except InvalidRepositoryUrl as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    existing = db.scalar(select(Repository).where(
        Repository.owner_id == user.id,
        Repository.repo_owner == parsed.owner,
        Repository.repo_name == parsed.name,
    ))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{parsed.owner}/{parsed.name} is already in your workspace")

    repo = Repository(
        owner_id=user.id, github_url=parsed.url, repo_owner=parsed.owner, repo_name=parsed.name,
        default_branch=parsed.branch or "main", display_name=f"{parsed.owner}/{parsed.name}",
        cloud_ai_allowed=body.cloud_ai_allowed,
    )
    db.add(repo)
    db.flush()
    version = RepositoryVersion(repository_id=repo.id, branch=repo.default_branch,
                                status=JobStatus.queued)
    db.add(version)
    db.flush()
    job = IndexingJob(
        repository_id=repo.id, version_id=version.id,
        idempotency_key=f"{repo.id}:{datetime.now(UTC).isoformat()}",
        status=JobStatus.queued, stage="queued", progress=0,
    )
    db.add(job)
    db.commit()

    from app.db.session import SessionLocal

    job_queue.submit(lambda: run_indexing(job.id, SessionLocal))
    return _repo_out(db, repo)


@router.get("", response_model=list[RepositoryOut])
def list_repositories(user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> list[RepositoryOut]:
    repos = db.scalars(select(Repository).where(Repository.owner_id == user.id)
                       .order_by(Repository.created_at.desc())).all()
    return [_repo_out(db, r) for r in repos]


@router.get("/{repo_id}", response_model=RepositoryOut)
def get_repository(repo_id: str, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> RepositoryOut:
    return _repo_out(db, _get_owned_repo(db, repo_id, user))


class UpdateRepositoryRequest(BaseModel):
    cloud_ai_allowed: bool


@router.patch("/{repo_id}", response_model=RepositoryOut)
def update_repository(repo_id: str, body: UpdateRepositoryRequest,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> RepositoryOut:
    repo = _get_owned_repo(db, repo_id, user)
    repo.cloud_ai_allowed = body.cloud_ai_allowed
    db.commit()
    return _repo_out(db, repo)


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repository(repo_id: str, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> None:
    repo = _get_owned_repo(db, repo_id, user)
    db.delete(repo)
    db.commit()


@router.post("/{repo_id}/reanalyze", response_model=RepositoryOut, status_code=status.HTTP_202_ACCEPTED)
def reanalyze(repo_id: str, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> RepositoryOut:
    repo = _get_owned_repo(db, repo_id, user)
    version = RepositoryVersion(repository_id=repo.id, branch=repo.default_branch,
                                status=JobStatus.queued)
    db.add(version)
    db.flush()
    job = IndexingJob(
        repository_id=repo.id, version_id=version.id,
        idempotency_key=f"{repo.id}:re:{datetime.now(UTC).isoformat()}",
        status=JobStatus.queued, stage="queued", progress=0,
    )
    db.add(job)
    db.commit()
    from app.db.session import SessionLocal

    job_queue.submit(lambda: run_indexing(job.id, SessionLocal))
    return _repo_out(db, repo)


@router.get("/{repo_id}/status", response_model=JobOut)
def repo_status(repo_id: str, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> JobOut:
    _get_owned_repo(db, repo_id, user)
    job = db.scalar(select(IndexingJob).where(IndexingJob.repository_id == repo_id)
                    .order_by(IndexingJob.created_at.desc()).limit(1))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No indexing job for this repository")
    return JobOut(id=job.id, status=job.status, stage=job.stage,
                  progress=job.progress, error_message=job.error_message)


@router.get("/{repo_id}/tree", response_model=list[FileNode])
def file_tree(repo_id: str, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> list[FileNode]:
    _get_owned_repo(db, repo_id, user)
    version = _latest_version(db, repo_id)
    if version is None:
        return []
    files = db.scalars(select(RepositoryFile).where(RepositoryFile.version_id == version.id)
                       .order_by(RepositoryFile.path)).all()
    return [FileNode(id=f.id, path=f.path, language=f.language, size_bytes=f.size_bytes,
                     is_test=f.is_test, is_config=f.is_config, layer=f.layer) for f in files]


@router.get("/{repo_id}/files/{file_id}")
def file_content(repo_id: str, file_id: str, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> dict:
    _get_owned_repo(db, repo_id, user)
    f = db.get(RepositoryFile, file_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return {"id": f.id, "path": f.path, "language": f.language, "content": f.content,
            "size_bytes": f.size_bytes, "is_test": f.is_test}
