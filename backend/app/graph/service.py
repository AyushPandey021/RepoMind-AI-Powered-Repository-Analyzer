"""Dependency graph construction and impact analysis via NetworkX."""
from __future__ import annotations

from collections import defaultdict

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import ApiEndpoint, CodeDependency, RepositoryFile


class RepoGraph:
    """File-level dependency graph for one repository version."""

    def __init__(self, version_id: str, db: Session) -> None:
        self.version_id = version_id
        self.g = nx.DiGraph()
        self._file_by_path: dict[str, RepositoryFile] = {}
        self._load(db)

    def _load(self, db: Session) -> None:
        files = db.scalars(
            select(RepositoryFile).where(RepositoryFile.version_id == self.version_id)
        ).all()
        self._file_by_path = {f.path: f for f in files}
        self._file_id_to_path = {f.id: f.path for f in files}
        for f in files:
            self.g.add_node(f.path, file_id=f.id, language=f.language, layer=f.layer,
                            is_test=f.is_test)
        deps = db.scalars(
            select(CodeDependency).where(CodeDependency.version_id == self.version_id,
                                         CodeDependency.dep_kind == "import")
        ).all()
        for d in deps:
            if d.source_file_id and d.target_path:
                src_path = self._file_id_to_path.get(d.source_file_id)
                if src_path and src_path != d.target_path:
                    self.g.add_edge(src_path, d.target_path, evidence=d.evidence.value)

    # -- queries ---------------------------------------------------------
    def dependencies_of(self, path: str, transitive: bool = False) -> list[str]:
        if path not in self.g:
            return []
        if transitive:
            return sorted(nx.descendants(self.g, path))
        return sorted(self.g.successors(path))

    def dependents_of(self, path: str, transitive: bool = False) -> list[str]:
        """Files that import this file - the core of impact analysis."""
        if path not in self.g:
            return []
        if transitive:
            return sorted(nx.ancestors(self.g, path))
        return sorted(self.g.predecessors(path))

    def impact_summary(self, path: str) -> dict:
        direct = self.dependents_of(path)
        transitive = self.dependents_of(path, transitive=True)
        indirect = [p for p in transitive if p not in set(direct)]
        return {
            "file_path": path,
            "direct_dependents": direct,
            "indirect_dependents": indirect,
            "total_affected": len(transitive),
            "direct_dependencies": self.dependencies_of(path),
        }

    def layer_stats(self) -> dict:
        layers: dict[str, int] = defaultdict(int)
        for _, data in self.g.nodes(data=True):
            layers[data.get("layer") or "other"] += 1
        return dict(layers)

    def architecture_payload(self, max_nodes: int = 400) -> dict:
        """Nodes/edges payload shaped for React Flow."""
        nodes = []
        file_ids: dict[str, str] = {}
        for path, data in list(self.g.nodes(data=True))[:max_nodes]:
            file_ids[path] = data.get("file_id", "")
            nodes.append({
                "id": path,
                "file_id": data.get("file_id", ""),
                "language": data.get("language", ""),
                "layer": data.get("layer", "other"),
                "is_test": data.get("is_test", False),
            })
        edges = []
        for src, dst, data in self.g.edges(data=True):
            if src in file_ids and dst in file_ids:
                edges.append({
                    "source": src, "target": dst,
                    "evidence": data.get("evidence", "static"),
                })
        return {"nodes": nodes, "edges": edges, "truncated": len(self.g.nodes) > max_nodes}


def match_http_calls_to_endpoints(db: Session, version_id: str) -> list[dict]:
    """Connect inferred frontend http_call edges to backend endpoints by path.

    Returns pairs of (frontend file, endpoint). Matching is heuristic:
    an exact path match or a backend path starting with the call path.
    """
    endpoints = db.scalars(
        select(ApiEndpoint).where(ApiEndpoint.version_id == version_id)
    ).all()
    calls = db.scalars(
        select(CodeDependency).where(CodeDependency.version_id == version_id,
                                     CodeDependency.dep_kind == "http_call")
    ).all()
    ep_by_path: dict[str, ApiEndpoint] = {}
    for ep in endpoints:
        ep_by_path.setdefault(ep.path, ep)
        # also index path without method params for prefix matching
    matched = []
    files = {f.id: f.path for f in db.scalars(
        select(RepositoryFile).where(RepositoryFile.version_id == version_id)).all()}
    for call in calls:
        target = call.target_path
        ep = ep_by_path.get(target)
        if ep is None:
            for ep_path, candidate in ep_by_path.items():
                if ep_path.startswith(target) or target.startswith(ep_path.rstrip("/")):
                    ep = candidate
                    break
        if ep is not None and call.source_file_id:
            matched.append({
                "frontend_file": files.get(call.source_file_id, ""),
                "endpoint_method": ep.method,
                "endpoint_path": ep.path,
                "endpoint_file_id": ep.file_id,
            })
    return matched
