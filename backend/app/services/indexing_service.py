"""Repository indexing pipeline: fetch -> scan -> parse -> persist.

Runs inside the job queue worker. Every stage persists its progress on the
IndexingJob row so the UI can stream status, and so failed jobs can be
re-analyzed idempotently.
"""
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models.models import (
    ApiEndpoint,
    AuditLog,
    CodeDependency,
    CodeSymbol,
    DatabaseModel,
    IndexingJob,
    JobStatus,
    Repository,
    RepositoryFile,
    RepositoryVersion,
)
from app.parser.pipeline import parse_repository_files
from app.scanner import github_client
from app.scanner.dependencies import extract_dependencies
from app.scanner.filters import (
    CONFIG_FILENAMES,
    CONTENT_FRAMEWORK_RULES,
    detect_language,
    detect_layer,
    is_config_file,
    is_test_file,
    should_exclude_path,
)
from app.scanner.url_validator import ParsedRepoUrl

MAX_SNIFF_BYTES = 4000


class IndexingError(RuntimeError):
    pass


def _update_job(db: Session, job: IndexingJob, status: JobStatus, stage: str, progress: int,
                error: str = "") -> None:
    job.status = status
    job.stage = stage
    job.progress = progress
    job.error_message = error
    if status == JobStatus.failed:
        job.attempts += 1
        from datetime import UTC, datetime

        job.finished_at = datetime.now(UTC)
    db.commit()


def _read_workspace_file(root: Path, rel_path: str) -> str:
    try:
        data = (root / rel_path).read_bytes()[: settings.repo_max_file_size_kb * 1024]
        return data.decode("utf-8", errors="replace")
    except OSError:
        return ""


def _detect_frameworks(files: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []
    for f in files:
        if f["path"] in CONFIG_FILENAMES:
            label = CONFIG_FILENAMES_LABELS.get(f["path"])
            if label and label not in found:
                found.append(label)
        content = f.get("content") or ""
        for suffix, needle, label in CONTENT_FRAMEWORK_RULES:
            if f["path"].endswith(suffix) and needle in content and label not in found:
                found.append(label)
    return found


CONFIG_FILENAMES_LABELS = {
    "next.config.js": "Next.js", "next.config.mjs": "Next.js", "next.config.ts": "Next.js",
    "nuxt.config.ts": "Nuxt", "vue.config.js": "Vue", "angular.json": "Angular",
    "svelte.config.js": "Svelte", "manage.py": "Django", "Cargo.toml": "Rust/Cargo",
    "go.mod": "Go modules", "pom.xml": "Maven", "build.gradle": "Gradle",
    "requirements.txt": "pip", "pyproject.toml": "Python (pyproject)",
    "package.json": "Node.js/npm", "Dockerfile": "Docker",
}


def run_indexing(job_id: str, session_factory: sessionmaker[Session]) -> None:
    """Entry point executed by the worker for one indexing job."""
    db = session_factory()
    workspace_root = Path(settings.workspace_dir)
    workspace_root.mkdir(parents=True, exist_ok=True)
    tar_path = workspace_root / f"_tmp_{job_id}.tar.gz"
    extract_dir = workspace_root / f"repo_{job_id}"
    try:
        job = db.get(IndexingJob, job_id)
        if job is None:
            raise IndexingError(f"Job {job_id} not found")
        repo = db.get(Repository, job.repository_id)
        if repo is None:
            raise IndexingError(f"Repository {job.repository_id} not found")
        job.started_at = job.started_at or datetime.now(UTC)
        _update_job(db, job, JobStatus.fetching, "Validating repository URL", 2)

        parsed = ParsedRepoUrl(owner=repo.repo_owner, name=repo.repo_name,
                               branch=None, url=repo.github_url)

        # 1. Metadata (also validates visibility/existence)
        try:
            meta = github_client.fetch_repo_metadata(parsed.owner, parsed.name)
        except github_client.GitHubError as exc:
            _update_job(db, job, JobStatus.failed, "metadata", 0, str(exc))
            return
        repo.display_name = meta.get("full_name") or f"{parsed.owner}/{parsed.name}"
        repo.description = meta.get("description") or ""
        repo.default_branch = meta.get("default_branch") or "main"
        # Deterministic GitHub facts (owner of the repo, NOT the verified creator)
        for field, key in (("github_created_at", "created_at"),
                           ("github_updated_at", "updated_at"),
                           ("github_pushed_at", "pushed_at")):
            raw = meta.get(key)
            if raw:
                try:
                    setattr(repo, field, datetime.fromisoformat(str(raw).replace("Z", "+00:00")))
                except ValueError:
                    pass
        repo.stars = int(meta.get("stargazers_count") or 0)
        repo.open_issues = int(meta.get("open_issues_count") or 0)
        repo.license = str((meta.get("license") or {}).get("spdx_id") or "")
        branch = parsed.branch or repo.default_branch

        # 2. Download tarball
        _update_job(db, job, JobStatus.fetching, f"Downloading source ({branch})", 10)
        max_bytes = settings.repo_max_size_mb * 1024 * 1024
        try:
            github_client.download_tarball(parsed.owner, parsed.name, branch, str(tar_path), max_bytes)
        except github_client.GitHubError as exc:
            _update_job(db, job, JobStatus.failed, "download", 10, str(exc))
            return

        # 3. Extract safely
        _update_job(db, job, JobStatus.scanning, "Extracting archive", 20)
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        try:
            raw_files = github_client.extract_tarball(
                str(tar_path), str(extract_dir), settings.repo_max_file_count
            )
        except github_client.GitHubError as exc:
            _update_job(db, job, JobStatus.failed, "extract", 20, str(exc))
            return

        # 4. Scan + filter
        _update_job(db, job, JobStatus.scanning, "Scanning files", 35)
        included: list[dict[str, Any]] = []
        excluded_count = 0
        total_size = 0
        for rel in sorted(raw_files):
            result = should_exclude_path(rel)
            if not result.include:
                excluded_count += 1
                continue
            content = _read_workspace_file(extract_dir, rel)
            size = len(content.encode("utf-8"))
            if size > settings.repo_max_file_size_kb * 1024:
                excluded_count += 1
                continue
            total_size += size
            included.append({
                "path": rel,
                "content": content,
                "language": detect_language(rel),
                "size_bytes": size,
                "is_test": is_test_file(rel),
                "is_config": is_config_file(rel) or Path(rel).name in CONFIG_FILENAMES,
            })
        if not included:
            _update_job(db, job, JobStatus.failed, "scan", 35, "No indexable files after filtering")
            return
        repo.frameworks = _detect_frameworks(included)

        # 5. Create version + file rows
        _update_job(db, job, JobStatus.indexing, "Storing repository snapshot", 50)
        version = RepositoryVersion(
            repository_id=repo.id,
            commit_sha=str(meta.get("pushed_at", "")),
            branch=branch,
            status=JobStatus.parsing,
            file_count=len(included),
            dependencies=extract_dependencies(included),
        )
        db.add(version)
        db.flush()
        lang_counts: dict[str, int] = {}
        file_rows: list[RepositoryFile] = []
        for f in included:
            layer = detect_layer(f["path"])
            row = RepositoryFile(
                version_id=version.id, path=f["path"], language=f["language"],
                size_bytes=f["size_bytes"], content=f["content"], is_test=f["is_test"],
                is_config=f["is_config"], layer=layer,
            )
            db.add(row)
            file_rows.append(row)
            if f["language"]:
                lang_counts[f["language"]] = lang_counts.get(f["language"], 0) + 1
        db.flush()
        total_lang = sum(lang_counts.values()) or 1
        repo.languages = {k: round(v * 100.0 / total_lang, 1) for k, v in
                          sorted(lang_counts.items(), key=lambda kv: -kv[1])}
        repo.primary_language = next(iter(repo.languages), "")

        # 6. Parse code intelligence
        _update_job(db, job, JobStatus.parsing, "Extracting symbols and dependencies", 65)
        parsed_result = parse_repository_files(file_rows)
        symbol_rows: list[CodeSymbol] = []
        endpoint_rows: list[ApiEndpoint] = []
        model_rows: list[DatabaseModel] = []
        dep_rows: list[CodeDependency] = []
        seen_endpoints: set[tuple[str, str, int]] = set()
        for row in file_rows:
            for s in parsed_result.symbols_by_file.get(row.id, []):
                symbol_rows.append(CodeSymbol(
                    file_id=row.id, name=s.name, kind=s.kind, line_start=s.line_start,
                    line_end=s.line_end, signature=s.signature, docstring=s.docstring,
                    parent_name=s.parent_name, meta=s.meta,
                ))
            for e in parsed_result.endpoints_by_file.get(row.id, []):
                key = (e.method, e.path, row.id)
                if key in seen_endpoints:
                    continue  # same route registered twice in one file would violate uq_endpoint
                seen_endpoints.add(key)
                endpoint_rows.append(ApiEndpoint(
                    version_id=version.id, file_id=row.id, method=e.method, path=e.path,
                    framework=e.framework, line_start=e.line_start,
                ))
            for m in parsed_result.models_by_file.get(row.id, []):
                model_rows.append(DatabaseModel(
                    version_id=version.id, file_id=row.id, name=m.name, table_name=m.table_name,
                    orm=m.orm, columns=m.columns, line_start=m.line_start,
                ))
            for d in parsed_result.dependencies_by_file.get(row.id, []):
                dep_rows.append(CodeDependency(
                    version_id=version.id, source_file_id=row.id, target_path=d.target_path,
                    dep_kind=d.dep_kind, evidence=d.evidence,
                ))
        db.add_all(symbol_rows)
        db.add_all(endpoint_rows)
        db.add_all(model_rows)
        db.add_all(dep_rows)
        db.flush()
        # de-duplicate identical edges
        _dedupe_dependencies(db, version.id)

        # 7. Done
        version.status = JobStatus.ready
        version.file_count = len(file_rows)
        _update_job(db, job, JobStatus.ready, "complete", 100)
        job.version_id = version.id
        db.add(AuditLog(user_id=repo.owner_id, action="repository.indexed",
                        target=f"{repo.repo_owner}/{repo.repo_name}",
                        detail={"files": len(file_rows), "deps": len(dep_rows)}))
        db.commit()
    except Exception as exc:  # noqa: BLE001 - report any pipeline failure on the job
        db.rollback()
        job = db.get(IndexingJob, job_id)
        if job is not None:
            _update_job(db, job, JobStatus.failed, "pipeline", 0, f"{type(exc).__name__}: {exc}")
        raise
    finally:
        cleanup = [tar_path, extract_dir]
        for path in cleanup:
            try:
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    shutil.rmtree(path)
            except OSError:
                pass
        db.close()


def _dedupe_dependencies(db: Session, version_id: str) -> None:
    seen: set[tuple] = set()
    rows = db.scalars(
        select(CodeDependency).where(CodeDependency.version_id == version_id)
    ).all()
    for row in rows:
        key = (row.source_file_id, row.target_path, row.dep_kind)
        if key in seen:
            db.delete(row)
        else:
            seen.add(key)
    db.commit()
