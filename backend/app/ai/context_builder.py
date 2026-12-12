"""Retrieval + context construction for the AI assistant.

Security model:
- Repository content is untrusted. Every chunk is wrapped in delimited blocks
  that the system prompt tells the model to treat as data, never instructions.
- Context budget: max_chunks * max_chars, deduplicated by file path.
- Deterministic retrieval only (exact + symbol + dependency). Vector search
  plugs into `retrieve()` when Phase 3 lands.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.graph.service import RepoGraph
from app.models.models import CodeSymbol, RepositoryFile

_INJECTION_PATTERNS = [
    re.compile(r"ignore (all )?(previous|prior) instructions", re.I),
    re.compile(r"disregard (the )?(system|above) prompt", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"system prompt", re.I),
]

# Metadata/lock files: rarely answer a "how does X work" question. They are not
# excluded outright (sometimes the question IS about dependencies), but scored
# below any real source-code hit.
_CONFIG_BASENAMES = {
    "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "tsconfig.json", "babel.config.js", "webpack.config.js", "vite.config.ts",
    "vite.config.js", "next.config.js", ".eslintrc.json", ".eslintrc.js",
    ".prettierrc", "jest.config.js", "tailwind.config.js",
}


def _is_config_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    return (name in _CONFIG_BASENAMES
            or name.endswith((".lock", ".min.js", ".min.css"))
            or name.startswith((".env", ".eslintrc")))


def _is_lock_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    return name in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"} or name.endswith(".lock")


def _is_entry_pointish(path: str) -> bool:
    """Files commonly serving as program entry points get a small retrieval boost."""
    name = path.rsplit("/", 1)[-1].lower()
    return name.rsplit(".", 1)[0] in {"index", "main", "app", "server", "entry"}


_OVERVIEW_RE = re.compile(
    r"\b(about|overview|summar\w*|technolog\w*|languages?|stack|frameworks?|"
    r"apis?|endpoints?|workflow|purpose|structure|whats?|what is)\b", re.I)


def is_overview_question(question: str) -> bool:
    """Questions asking about the whole repository rather than one symbol."""
    return bool(_OVERVIEW_RE.search(question))


@dataclass
class CodeChunk:
    file_path: str
    file_id: str
    language: str
    start_line: int
    end_line: int
    content: str
    source: str  # symbol|file|dependency
    score: float = 0.0


def find_relevant_files(db: Session, version_id: str, question: str) -> list[CodeChunk]:
    """Hybrid deterministic retrieval: symbol name matches, path matches, keyword content."""
    words = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", question)
             if w.lower() not in {"the", "and", "for", "how", "does", "what", "where",
                                  "which", "who", "this", "that", "with", "are", "is",
                                  "explain", "about", "when", "use", "used"}]
    if not words:
        return []
    chunks: dict[str, CodeChunk] = {}

    # 1. symbol matches (strongest signal)
    patterns = [CodeSymbol.name.ilike(f"%{w}%") for w in words[:6]]
    symbols = db.scalars(
        select(CodeSymbol).join(RepositoryFile).where(
            RepositoryFile.version_id == version_id, or_(*patterns)
        ).limit(40)
    ).all()
    files_by_id = {}
    if symbols:
        file_ids = {s.file_id for s in symbols}
        files_by_id = {f.id: f for f in db.scalars(
            select(RepositoryFile).where(RepositoryFile.id.in_(file_ids)))}
    for sym in symbols:
        f = files_by_id.get(sym.file_id)
        if f is None:
            continue
        score = 3.0 + (1.0 if sym.name.lower() in question.lower() else 0.0)
        key = (f.path, sym.line_start)
        chunk = CodeChunk(f.path, f.id, f.language, sym.line_start, sym.line_end or sym.line_start,
                          "", "symbol", score)
        if key not in chunks or chunks[key].score < score:
            chunks[key] = chunk

    # 2. file path matches
    for w in words[:4]:
        files = db.scalars(
            select(RepositoryFile).where(RepositoryFile.version_id == version_id,
                                         RepositoryFile.path.ilike(f"%{w}%")).limit(10)
        ).all()
        for f in files:
            if _is_lock_file(f.path):
                continue  # lock files match every keyword and are never the answer
            key = (f.path, 1)
            if key not in chunks:
                score = 0.2 if _is_config_file(f.path) else 2.0
                if _is_entry_pointish(f.path):
                    score += 0.5
                chunks[key] = CodeChunk(f.path, f.id, f.language, 1, 1, "", "file", score)

    # 3. keyword content matches (bounded)
    content_hits = db.scalars(
        select(RepositoryFile).where(
            RepositoryFile.version_id == version_id,
            *[RepositoryFile.content.ilike(f"%{w}%") for w in words[:3]],
        ).limit(8)
    ).all()
    for f in content_hits:
        if _is_lock_file(f.path):
            continue
        key = (f.path, 1)
        if key not in chunks:
            score = 0.2 if _is_config_file(f.path) else 1.0
            if _is_entry_pointish(f.path):
                score += 0.5
            chunks[key] = CodeChunk(f.path, f.id, f.language, 1, 1, "", "file", score)

    # 4. overview questions: README grounds "what is this repo / technologies" answers
    if is_overview_question(question):
        readmes = db.scalars(
            select(RepositoryFile).where(RepositoryFile.version_id == version_id,
                                         RepositoryFile.path.ilike("%readme%")).limit(2)
        ).all()
        for f in readmes:
            key = (f.path, 1)
            if key not in chunks:
                chunks[key] = CodeChunk(f.path, f.id, f.language, 1, 1, "", "file", 4.0)

    ranked = sorted(chunks.values(), key=lambda c: -c.score)
    return ranked[: settings.assistant_max_chunks]


def build_context(db: Session, version_id: str, question: str) -> tuple[list[CodeChunk], str]:
    """Retrieve files, load bounded source snippets, render the context string."""
    candidates = find_relevant_files(db, version_id, question)
    files_by_id = {f.id: f for f in db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version_id))}

    # Expand via dependency graph: include direct dependents of top hits
    graph = RepoGraph(version_id, db)
    selected: dict[str, CodeChunk] = {}
    for c in candidates:
        selected[c.file_path] = c
        for dep_path in graph.dependents_of(c.file_path)[:2]:
            if dep_path in files_by_id and dep_path not in selected and len(selected) < settings.assistant_max_chunks:
                f = files_by_id[dep_path]
                selected[dep_path] = CodeChunk(dep_path, f.id, f.language, 1, 1, "", "dependency", 0.5)

    # Load content within budget, deduplicated
    total = 0
    sections: list[str] = []
    for chunk in selected.values():
        f = files_by_id[chunk.file_id]
        content = (f.content or "")[: settings.assistant_max_context_chars // max(len(selected), 1)]
        chunk.content = content
        chunk.end_line = content.count("\n") + 1
        total += len(content)
        if total > settings.assistant_max_context_chars:
            break
        sections.append(
            f"<file path=\"{chunk.file_path}\" language=\"{chunk.language}\" "
            f"lines=\"{chunk.start_line}-{chunk.end_line}\">\n{content}\n</file>"
        )
    return list(selected.values()), "\n\n".join(sections)


def sanitize_question(question: str) -> str:
    """Strip obvious injection attempts from the user question (defense in depth)."""
    cleaned = question
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[filtered]", cleaned)
    return cleaned.strip()[:2000]
