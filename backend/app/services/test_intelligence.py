"""Test intelligence: test discovery, test-to-source mapping, coverage gaps.

Deterministic only: all outputs derive from the indexed file set and the
static import graph. The LLM-backed recommendation endpoint layers on top of
this evidence and degrades gracefully when no provider is available.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.prompts.prompts import TEST_RECOMMENDATION_PROMPT
from app.ai.providers.base import ChatMessage
from app.graph.service import RepoGraph
from app.models.models import RepositoryFile


def _version_files(db: Session, version_id: str) -> list[RepositoryFile]:
    return db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version_id)
    ).all()


def test_inventory(db: Session, version_id: str) -> dict:
    """Test files plus the source files each one (transitively) exercises."""
    graph = RepoGraph(version_id, db)
    tests = [f for f in _version_files(db, version_id) if f.is_test]
    items = []
    for t in sorted(tests, key=lambda f: f.path):
        exercised = sorted(
            p for p in graph.dependencies_of(t.path, transitive=True)
            if p in graph.g and not graph.g.nodes[p].get("is_test")
        )
        items.append({
            "path": t.path,
            "language": t.language,
            "size_bytes": t.size_bytes,
            "exercises": exercised,
        })
    return {"test_files": items, "total": len(items)}


def coverage_gaps(db: Session, version_id: str, limit: int = 50) -> list[dict]:
    """Source files no test reaches, prioritized by how many modules depend on them."""
    graph = RepoGraph(version_id, db)
    covered: set[str] = set()
    for f in _version_files(db, version_id):
        if not f.is_test or f.path not in graph.g:
            continue
        covered.update(
            p for p in graph.dependencies_of(f.path, transitive=True)
            if p in graph.g and not graph.g.nodes[p].get("is_test")
        )
    gaps = []
    for path in graph.g.nodes:
        if path in covered or graph.g.nodes[path].get("is_test"):
            continue
        gaps.append({
            "path": path,
            "language": graph.g.nodes[path].get("language", ""),
            "dependents": len(list(graph.g.predecessors(path))),
        })
    gaps.sort(key=lambda g: -g["dependents"])
    return gaps[:limit]


def build_recommendation_messages(db: Session, version_id: str,
                                  file_path: str) -> list[ChatMessage] | None:
    """Assemble bounded evidence for the LLM test advisor, or None if file unknown."""
    graph = RepoGraph(version_id, db)
    if file_path not in graph.g:
        return None
    files_by_path = {f.path: f for f in _version_files(db, version_id)}
    target = files_by_path[file_path]

    # Convention examples: up to two existing test files
    example_tests = [f for f in files_by_path.values() if f.is_test][:2]
    example_blocks = "\n\n".join(
        f'<file path="{t.path}">\n{(t.content or "")[:4000]}\n</file>' for t in example_tests
    ) or "(no existing test files found)"

    dependents = graph.dependents_of(file_path, transitive=True)[:10]
    target_content = (target.content or "")[:6000]
    user_content = (
        f"Source file to test:\n"
        f'<file path="{file_path}" language="{target.language}">\n{target_content}\n</file>\n\n'
        f"Modules that (statically) depend on it: {', '.join(dependents) or '(none found)'}\n\n"
        f"Existing test files (for convention reference):\n\n{example_blocks}"
    )
    return [
        ChatMessage(role="system", content=TEST_RECOMMENDATION_PROMPT),
        ChatMessage(role="user", content=user_content),
    ]
