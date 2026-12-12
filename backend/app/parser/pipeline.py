"""Parsing pipeline: routes each file to its language extractor and resolves
import statements to concrete repository file paths.

Import resolution rules (documented in ARCHITECTURE.md):
- Python: dotted module path -> candidate paths a/b/c.py or a/b/c/__init__.py,
  including a relative-import prefix from the importing file's directory.
- JS/TS: relative specifiers ('./x', '../x') get extension candidates
  (.ts, .tsx, .js, .jsx, /index.ts, ...). Absolute package imports are kept as
  external and dropped from the graph.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.parser import python_parser, tree_sitter_parser
from app.parser.base import ParsedDependency, ParseResult

JS_EXTENSIONS = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
                 "/index.ts", "/index.tsx", "/index.js", "/index.jsx"]


@dataclass
class PipelineResult:
    """Extraction output, keyed by RepositoryFile.id."""

    symbols_by_file: dict[str, list] = field(default_factory=dict)
    endpoints_by_file: dict[str, list] = field(default_factory=dict)
    models_by_file: dict[str, list] = field(default_factory=dict)
    dependencies_by_file: dict[str, list] = field(default_factory=dict)


def _resolve_python_import(module: str, importer_path: str, all_paths: set[str]) -> str:
    """Resolve a Python dotted module to a repo file path; '' if external."""
    if module.startswith("."):
        level = len(module) - len(module.lstrip("."))
        base_parts = (importer_path.rsplit("/", 1)[0].split("/") if "/" in importer_path else [])
        # each extra dot climbs one package level above the importer's package
        for _ in range(level - 1):
            if base_parts:
                base_parts.pop()
        tail = module[level:]
        if not tail:
            return ""
        parts = base_parts + tail.split(".")
    else:
        parts = module.split(".")
    for candidate in ("/".join(parts) + ".py", "/".join(parts) + "/__init__.py"):
        if candidate.lstrip("/") in all_paths:
            return candidate.lstrip("/")
    return ""


def _resolve_js_import(specifier: str, importer_path: str, all_paths: set[str]) -> str:
    if not specifier.startswith("."):
        return ""  # external package (react, express, ...) - not a repo edge
    base_dir = importer_path.rsplit("/", 1)[0] if "/" in importer_path else ""
    combined_parts = (base_dir + "/" + specifier).split("/") if base_dir else specifier.split("/")
    stack: list[str] = []
    for part in combined_parts:
        if part in ("", "."):
            continue
        if part == "..":
            if stack:
                stack.pop()
            continue
        stack.append(part)
    base = "/".join(stack)
    for ext in JS_EXTENSIONS:
        candidate = base + ext
        if candidate in all_paths:
            return candidate
    return ""


def _resolve_dependency(d: ParsedDependency, file_path: str, all_paths: set[str]) -> ParsedDependency:
    if d.dep_kind == "http_call":
        return d  # URL string, resolved later against api_endpoints
    if file_path.endswith(".py"):
        resolved = _resolve_python_import(d.target_path, file_path, all_paths)
    else:
        resolved = _resolve_js_import(d.target_path, file_path, all_paths)
    return ParsedDependency(target_path=resolved, dep_kind=d.dep_kind, evidence=d.evidence)


def parse_repository_files(file_rows: list) -> PipelineResult:
    """Run extractors over stored RepositoryFile rows (must have .id set)."""
    result = PipelineResult()
    all_paths = {f.path for f in file_rows}
    for row in file_rows:
        lang = row.language or ""
        parsed = ParseResult()
        if lang == "python":
            parsed = python_parser.parse_python(row.content or "")
        elif lang in ("javascript", "typescript"):
            parsed = tree_sitter_parser.parse_javascript(row.content or "", row.path, lang)
        else:
            continue

        result.symbols_by_file[row.id] = parsed.symbols
        if parsed.endpoints:
            result.endpoints_by_file[row.id] = parsed.endpoints
        if parsed.models:
            result.models_by_file[row.id] = parsed.models
        deps = [_resolve_dependency(d, row.path, all_paths) for d in parsed.dependencies]
        deps = [d for d in deps if d.target_path]
        if deps:
            result.dependencies_by_file[row.id] = deps
    return result
